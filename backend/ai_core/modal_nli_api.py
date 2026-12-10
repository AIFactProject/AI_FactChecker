import modal

MODEL_ID = "KairaXin/fact-checker-nli-deberta-v3"

image = (
    modal.Image.debian_slim(python_version="3.11")
    .pip_install(
        "fastapi[standard]",
        "transformers",
        "sentencepiece",
        "protobuf",
    )
    .pip_install(
        "torch",
        index_url="https://download.pytorch.org/whl/cpu",
    )
)

app = modal.App("fact-checker-nli-api", image=image)


@app.cls(cpu=2.0, memory=4096, scaledown_window=60)
class NLIService:
    @modal.enter()
    def load_model(self):
        import os
        from transformers import AutoModelForSequenceClassification, AutoTokenizer

        hf_token = os.getenv("HF_TOKEN")
        self.tokenizer = AutoTokenizer.from_pretrained(MODEL_ID, token=hf_token)
        self.model = AutoModelForSequenceClassification.from_pretrained(MODEL_ID, token=hf_token)
        self.model.eval()

    @modal.asgi_app()
    def api(self):
        import torch
        from fastapi import FastAPI
        from pydantic import BaseModel

        web_app = FastAPI(title="Fact Checker NLI Stance API")

        class PredictRequest(BaseModel):
            claim: str
            evidence: str

        @web_app.get("/")
        def health_check():
            return {"status": "ok", "model": MODEL_ID}

        @web_app.post("/predict")
        def predict(req: PredictRequest):
            inputs = self.tokenizer(
                req.claim,
                req.evidence,
                truncation=True,
                max_length=384,
                return_tensors="pt",
            )
            with torch.no_grad():
                logits = self.model(**inputs).logits[0]
                probs = torch.softmax(logits, dim=-1).tolist()

            scores = [
                {"label": self.model.config.id2label[idx], "score": round(float(prob), 6)}
                for idx, prob in enumerate(probs)
            ]
            return {"scores": scores}

        return web_app
