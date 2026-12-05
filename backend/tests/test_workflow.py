import json
import time

import httpx
import pymupdf
import pytest
from fastapi.testclient import TestClient
from groq import Groq

from app import chat, generation
from app.generation import Claim, GroundedAnswer, verified_claims
from app.main import app
from app.retrieval import reciprocal_rank_fusion

API = "/api/v1"


def report(name, figures, note):
    pdf = pymupdf.open()
    page = pdf.new_page()
    for text, x, y in [
        (name, 65, 65),
        ("CONSOLIDATED STATEMENTS OF OPERATIONS", 65, 90),
        ("In millions of USD", 65, 110),
        ("2023", 345, 145),
        ("2024", 465, 145),
        ("Revenue", 65, 175),
        (str(figures[0]), 345, 175),
        (str(figures[1]), 465, 175),
        ("Operating income", 65, 200),
        (str(figures[2]), 345, 200),
        (str(figures[3]), 465, 200),
        (note, 65, 245),
    ]:
        page.insert_text((x, y), text)
    content = pdf.tobytes()
    pdf.close()
    return content


def finish(client, doc_id):
    for _ in range(200):
        result = client.get(f"{API}/documents/{doc_id}/status").json()
        if result["status"] in {"completed", "failed"}:
            assert result["status"] == "completed", result
            return result
        time.sleep(0.05)
    pytest.fail("Ingestion did not finish")


def test_scoped_pdf_to_answer():
    with TestClient(app) as client:
        files = [
            (
                "files",
                (
                    "Northwind FY2024.pdf",
                    report(
                        "Northwind Inc.",
                        (100, 120, 20, 30),
                        "The company disclosed a supplier concentration risk.",
                    ),
                    "application/pdf",
                ),
            ),
            (
                "files",
                (
                    "Contoso FY2024.pdf",
                    report(
                        "Contoso Inc.",
                        (200, 210, 50, 60),
                        "The company disclosed currency exposure and credit risk.",
                    ),
                    "application/pdf",
                ),
            ),
            ("files", ("bad.pdf", b"invalid", "application/pdf")),
        ]
        uploaded = client.post(f"{API}/documents/upload", files=files)
        assert uploaded.status_code == 202
        assert len(uploaded.json()["errors"]) == 1
        first, second = [finish(client, item["id"])["id"] for item in uploaded.json()["documents"]]
        first_pdf = client.get(f"{API}/documents/{first}/file")
        assert first_pdf.status_code == 200 and first_pdf.content.startswith(b"%PDF")
        before = client.get(f"{API}/documents/{first}/pages/1").json()["evidence"]
        assert any(
            item["kind"] == "table" and item["structure"]["years"] == [2023, 2024] for item in before
        )
        lookup = client.post(
            f"{API}/retrieval/search", json={"query": "supplier concentration", "document_ids": [first]}
        )
        assert lookup.status_code == 200
        assert lookup.json()["results"] and all(
            item["document_id"] == first for item in lookup.json()["results"]
        )

        def session(mode, ids):
            return client.post(
                f"{API}/chat/sessions", json={"title": mode, "mode": mode, "document_ids": ids}
            )

        assert session("single", [first, second]).status_code == 422
        single = session("single", [first]).json()["id"]

        def ask(sid, question):
            response = client.post(f"{API}/chat/sessions/{sid}/query", json={"question": question})
            response.raise_for_status()
            return response.json()["assistant"]["details"]

        revenue = ask(single, "Hi, what was the revenue in FY2024?")
        assert revenue["numeric_answer"] == "120000000", revenue
        assert {source["document_id"] for source in revenue["citations"]} == {first}
        greeting = ask(single, "Hi!")
        assert greeting["answer_type"] == "greeting" and greeting["provider"] == "local"
        assert greeting["answer"].startswith("Hi! How are you?") and not greeting["citations"]
        for question, expected in (
            ("Hey, how are you?", "I'm ready to help"),
            ("I’m good!", "Glad to hear it"),
            ("Thank you!", "You're welcome"),
        ):
            reply = ask(single, question)
            assert reply["answer_type"] == "small_talk" and reply["provider"] == "local"
            assert reply["answer"].startswith(expected) and not reply["citations"]
        assert (
            ask(single, "How much did it grow compared with the previous year?")["numeric_answer"] == "20"
        )
        assert (
            ask(single, "What was Contoso's revenue in FY2024?")["answer_status"] == "insufficient_evidence"
        )
        mock = ask(single, "Explain the supplier concentration risk.")
        assert mock["provider"] == "mock" and mock["answer_status"] == "answered"
        sid = session("research", [first, second]).json()["id"]
        result = ask(sid, "Compare revenue growth between FY2023 and FY2024.")
        assert {item["result"] for item in result["calculations"]} == {"5", "20"}
        assert {source["document_id"] for source in result["citations"]} == {first, second}
        outside = next(source for source in result["citations"] if source["document_id"] == second)
        assert (
            client.get(f"{API}/evidence/{outside['id']}", params={"session_id": single}).status_code == 404
        )
        assert client.get(f"{API}/evidence/{outside['id']}", params={"session_id": sid}).status_code == 200
        assert len(client.get(f"{API}/chat/sessions/{single}/messages").json()) == 16
        assert (
            client.patch(f"{API}/chat/sessions/{single}", json={"document_ids": [second]}).status_code
            == 200
        )
        revised = ask(single, "What was FY2024 revenue?")
        assert revised["numeric_answer"] == "210000000"
        assert client.post(f"{API}/documents/{first}/reprocess").status_code == 202
        finish(client, first)
        after = client.get(f"{API}/documents/{first}/pages/1").json()["evidence"]
        assert {item["id"] for item in before} == {item["id"] for item in after}
        assert client.delete(f"{API}/documents/{second}").status_code == 204
        assert client.get(f"{API}/evidence/{outside['id']}").status_code == 404
        assert client.get(f"{API}/documents/{second}/file").status_code == 404
        assert client.get(f"{API}/chat/sessions/{single}/messages").json()[1]["details"]["citations"]


def test_verification_rejects_fabricated_quotes_and_numbers():
    excerpt = {"id": "in-scope", "text": "Total net sales of 394,328 were reported."}
    claims = [
        Claim(text="Net sales were 394,328", evidence_id="in-scope", quote=excerpt["text"]),
        Claim(text="Net sales were 500,000", evidence_id="in-scope", quote=excerpt["text"]),
        Claim(text="Net sales were 394,328", evidence_id="unknown", quote=excerpt["text"]),
    ]
    assert verified_claims(GroundedAnswer(claims=claims), [excerpt]) == claims[:1]
    assert reciprocal_rank_fusion(["a", "b"], ["c", "b"], constant=60)[0] == "b"


def test_groq_answers_general_questions_without_filing_evidence(monkeypatch):
    routed = []
    grounded = []
    model = "chat-routing-test"
    quote = "The company disclosed a supplier concentration risk."
    concept = "What does gross margin mean?"
    replies = {
        "hi": "Hi there! How are you?",
        concept: "Gross margin is gross profit divided by revenue.",
        "Can you give an example?": "At $100 revenue and $60 cost of sales, gross margin is 40%.",
        "How far is the Moon?": "About 384,400 kilometers on average.",
    }

    def handle(request):
        if request.url.path.endswith("/models"):
            return httpx.Response(
                200, json={"data": [{"id": model, "object": "model", "created": 0, "owned_by": "test"}]}
            )
        messages = json.loads(request.content)["messages"]
        inputs = json.loads(messages[1]["content"])
        question = inputs["question"]
        if "excerpts" in inputs:
            grounded.append(question)
            match = next(item for item in inputs["excerpts"] if quote in item["text"])
            payload = {"claims": [{"text": quote, "quote": quote, "evidence_id": match["id"]}]}
        else:
            routed.append(question)
            assert quote not in json.dumps(inputs)
            if question == "Can you give an example?":
                assert inputs == {"question": question, "previous_general_question": concept}
            else:
                assert inputs == {"question": question}
            if question == "good morning":
                return httpx.Response(401, json={"error": {"message": "test credentials"}})
            payload = (
                {"route": "general", "answer": replies[question]}
                if question in replies
                else {"route": "filing"}
            )
        return httpx.Response(
            200,
            json={
                "id": "test",
                "object": "chat.completion",
                "created": 0,
                "model": model,
                "choices": [
                    {
                        "index": 0,
                        "finish_reason": "stop",
                        "message": {"role": "assistant", "content": json.dumps(payload)},
                    }
                ],
            },
        )

    with httpx.Client(transport=httpx.MockTransport(handle)) as http:
        sdk = Groq(api_key="offline-routing-test", http_client=http, max_retries=0)
        monkeypatch.setattr(generation, "Groq", lambda **_: sdk)
        monkeypatch.setattr(generation.settings, "llm_provider", "groq")
        monkeypatch.setattr(generation.settings, "groq_api_key", "offline-routing-test")
        monkeypatch.setattr(generation.settings, "groq_model", model)
        groq = generation.GroqProvider()
        monkeypatch.setattr(chat, "provider", lambda: groq)
        with TestClient(app) as client:
            uploaded = client.post(
                f"{API}/documents/upload",
                files={"files": ("Routing FY2024.pdf", report("Routing Inc.", (100, 120, 20, 30), quote))},
            ).raise_for_status()
            document = finish(client, uploaded.json()["documents"][0]["id"])["id"]
            session = (
                client.post(
                    f"{API}/chat/sessions",
                    json={"title": "Routing test", "mode": "single", "document_ids": [document]},
                )
                .raise_for_status()
                .json()["id"]
            )
            path = f"{API}/chat/sessions/{session}/query"

            def ask(question):
                return (
                    client.post(path, json={"question": question})
                    .raise_for_status()
                    .json()["assistant"]["details"]
                )

            for question in ("hi", concept, "Can you give an example?", "How far is the Moon?"):
                result = ask(question)
                assert result["answer_type"] == "general" and result["provider"] == "groq"
                assert result["answer"] == replies[question] and not result["citations"]

            fallback = ask("good morning")
            assert fallback["provider"] == "local" and fallback["answer_type"] == "greeting"
            revenue = ask("Hi, what was Routing's revenue in FY2024?")
            assert revenue["numeric_answer"] == "120000000"
            assert revenue["citations"][0]["document_id"] == document
            assert ask("How much did it grow compared with the previous year?")["numeric_answer"] == "20"
            for question in (
                "Explain the supplier concentration risk in this filing.",
                "Explain supplier concentration.",
            ):
                result = ask(question)
                assert result["answer"] == quote and result["citations"][0]["document_id"] == document

    assert routed == [
        "hi",
        concept,
        "Can you give an example?",
        "How far is the Moon?",
        "good morning",
        "Explain supplier concentration.",
    ]
    assert grounded == [
        "Explain the supplier concentration risk in this filing.",
        "Explain supplier concentration.",
    ]
