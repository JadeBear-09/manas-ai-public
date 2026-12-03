"""AyurParam-2.9B on a Modal GPU, behind an OpenAI-compatible endpoint.

The MANAS-AI API talks to this with MANAS_LLM_PROVIDER=openai, so the same client also works
with llama.cpp or Ollama locally.

Setup (once):
    pip install modal && modal setup
    # Accept the model's access form at https://huggingface.co/bharatgenai/AyurParam first.
    modal secret create manas-ayurparam HF_TOKEN=hf_xxx MANAS_LLM_API_KEY=<long random string>
Download the weights into the volume once (about 11 GB, no GPU needed), then deploy:
    modal run deploy/modal/ayurparam_server.py::download
    modal deploy deploy/modal/ayurparam_server.py
Then set MANAS_LLM_BASE_URL=<printed url>/v1 and MANAS_LLM_API_KEY on the API.

Cost: Modal's Starter plan includes $30/month of free credit. An L4 is about $0.80/hour while a
container is running, and the app scales to zero after SCALEDOWN_SECONDS without requests.

Model notes (from the official card, checked 2026-11-29):
- Licence Apache-2.0, gated (needs an HF token that accepted the form), custom code.
- Weights are stored as F32 (about 11.4 GB) and loaded here in bf16 (about 5.7 GB).
- Context window 2048 tokens. Generation follows the card: temperature 0.6, top_p 0.95, top_k 50.
- The custom code is reported to break with the KV cache on recent transformers, so
  use_cache=False is the default (slower but correct). rope_scaling is forced to None.
"""

import hmac
import os
import time

import modal
from pydantic import BaseModel

MODEL_ID = "bharatgenai/AyurParam"
WEIGHTS_DIR = "/weights/AyurParam"
# Modal tries these in order and uses the first with free capacity (an L4 alone can queue for minutes).
# Override with e.g. AYURPARAM_GPU=L4 to pin one type.
GPU = os.environ.get("AYURPARAM_GPU", "L4,A10,T4").split(",")
SCALEDOWN_SECONDS = 120
MAX_CONTEXT = 2048
# Never run more than this many GPUs at once, however many requests arrive (they queue instead).
MAX_GPUS = int(os.environ.get("AYURPARAM_MAX_GPUS", "1"))
# Small models can loop on one phrase; a mild penalty makes that rarer. The API still rejects loops.
REPETITION_PENALTY = float(os.environ.get("AYURPARAM_REPETITION_PENALTY", "1.1"))
# Kept for existing clients: the endpoint URL is <workspace>--<WEB_LABEL>.modal.run
WEB_LABEL = "manas-ayurparam-ayurparam-web"

# Request models live at module level so FastAPI can resolve them (a class defined inside web()
# made FastAPI read the body as a query parameter and answer 422).
class Message(BaseModel):
    role: str
    content: str


class ChatRequest(BaseModel):
    model: str = MODEL_ID
    messages: list[Message]
    max_tokens: int = 300
    temperature: float = 0.6


image = modal.Image.debian_slim(python_version="3.11").pip_install(
    "torch==2.5.1",
    "transformers==4.53.1",
    "accelerate>=0.33",
    "safetensors>=0.4",
    "huggingface_hub>=0.24",
    "fastapi>=0.115",
    "pydantic>=2.7",
)
# The public endpoint runs on a CPU-only image: it checks the API key before anything wakes a GPU.
web_image = modal.Image.debian_slim(python_version="3.11").pip_install("fastapi>=0.115", "pydantic>=2.7")
volume = modal.Volume.from_name("ayurparam-weights", create_if_missing=True)
app = modal.App("manas-ayurparam")


def _download_weights() -> None:
    from huggingface_hub import snapshot_download

    if not os.path.exists(os.path.join(WEIGHTS_DIR, "config.json")):
        snapshot_download(MODEL_ID, local_dir=WEIGHTS_DIR, token=os.environ["HF_TOKEN"])
        volume.commit()


@app.function(
    image=image,
    volumes={"/weights": volume},
    secrets=[modal.Secret.from_name("manas-ayurparam")],
    timeout=3600,
)
def download() -> None:
    """Fetch the weights into the volume ahead of time, so the first request is not an 11 GB download."""
    _download_weights()
    print("weights ready in", WEIGHTS_DIR, sorted(os.listdir(WEIGHTS_DIR)))


@app.cls(
    image=image,
    gpu=GPU,
    volumes={"/weights": volume},
    secrets=[modal.Secret.from_name("manas-ayurparam")],
    scaledown_window=SCALEDOWN_SECONDS,
    timeout=600,
    max_containers=MAX_GPUS,
)
class AyurParam:
    """The GPU side. It has no web endpoint of its own; only ayurparam_web (below) calls it."""

    @modal.enter()
    def load(self) -> None:
        import torch
        from transformers import AutoConfig, AutoModelForCausalLM, AutoTokenizer

        _download_weights()

        config = AutoConfig.from_pretrained(WEIGHTS_DIR, trust_remote_code=True)
        config.rope_scaling = None  # newer transformers fill this in and break the custom RoPE init
        self.tokenizer = AutoTokenizer.from_pretrained(WEIGHTS_DIR, trust_remote_code=False)
        self.model = AutoModelForCausalLM.from_pretrained(
            WEIGHTS_DIR, config=config, trust_remote_code=True, torch_dtype=torch.bfloat16
        ).to("cuda")
        self.model.eval()
        self.torch = torch

    def _prompt(self, messages: list[dict[str, str]]) -> str:
        # Card style "Context-based QA": <context> ... <user> ... <assistant>, plus the
        # <actual_response> opener used by the tokenizer's chat template (EOS is </actual_response>).
        system = " ".join(m["content"].strip() for m in messages if m["role"] == "system")
        user = "\n\n".join(m["content"].strip() for m in messages if m["role"] == "user")
        context = f"<context> {system} " if system else ""
        return f"{context}<user> {user} <assistant><actual_response>"

    @modal.method()
    def ping(self) -> str:
        """Does nothing; calling it starts (warms) a GPU container ahead of a demo."""
        return "warm"

    @modal.method()
    def generate(self, messages: list[dict[str, str]], max_tokens: int, temperature: float) -> tuple[str, int, int]:
        prompt = self._prompt(messages)
        ids = self.tokenizer(prompt, return_tensors="pt").input_ids
        budget = MAX_CONTEXT - max_tokens
        if ids.shape[1] > budget:
            raise ValueError(f"prompt is {ids.shape[1]} tokens; the limit with max_tokens={max_tokens} is {budget}")
        ids = ids.to("cuda")
        with self.torch.no_grad():
            out = self.model.generate(
                ids,
                max_new_tokens=max_tokens,
                do_sample=temperature > 0,
                temperature=max(temperature, 1e-3),
                top_p=0.95,
                top_k=50,
                repetition_penalty=REPETITION_PENALTY,
                eos_token_id=self.tokenizer.eos_token_id,
                pad_token_id=self.tokenizer.pad_token_id,
                use_cache=os.environ.get("AYURPARAM_USE_CACHE") == "1",
            )
        new_tokens = out[0][ids.shape[1] :]
        text = self.tokenizer.decode(new_tokens, skip_special_tokens=True)
        text = text.split("</actual_response>")[0].replace("<actual_response>", "").strip()
        return text, ids.shape[1], len(new_tokens)


@app.function(image=web_image, secrets=[modal.Secret.from_name("manas-ayurparam")], timeout=600)
@modal.concurrent(max_inputs=20)
@modal.asgi_app(label=WEB_LABEL)
def ayurparam_web():  # noqa: ANN201 - Modal builds the ASGI app
    """OpenAI-compatible endpoint on a CPU container. Requests without the right key are refused here,
    so they never start a GPU; /health answers without touching the GPU at all."""
    from fastapi import FastAPI, Header, HTTPException

    api = FastAPI(title="AyurParam (OpenAI-compatible)", docs_url=None, redoc_url=None, openapi_url=None)
    expected = os.environ.get("MANAS_LLM_API_KEY", "")

    def require_key(authorization: str) -> None:
        if not expected:  # fail closed: a missing secret must not open the GPU to everyone
            raise HTTPException(503, "server has no API key configured")
        if not hmac.compare_digest(authorization.encode(), f"Bearer {expected}".encode()):
            raise HTTPException(401, "invalid API key")

    @api.get("/health")
    def health() -> dict[str, str]:
        return {"status": "ok", "model": MODEL_ID}

    @api.post("/v1/warm")
    def warm(authorization: str = Header(default="")) -> dict[str, str]:
        require_key(authorization)
        AyurParam().ping.spawn()
        return {"status": "warming"}

    @api.post("/v1/chat/completions")
    def chat(req: ChatRequest, authorization: str = Header(default="")) -> dict:
        require_key(authorization)
        try:
            text, n_in, n_out = AyurParam().generate.remote(
                [m.model_dump() for m in req.messages], min(req.max_tokens, 512), req.temperature
            )
        except ValueError as exc:
            raise HTTPException(400, str(exc)) from exc
        return {
            "id": f"chatcmpl-{int(time.time() * 1000)}",
            "object": "chat.completion",
            "created": int(time.time()),
            "model": MODEL_ID,
            "choices": [{"index": 0, "message": {"role": "assistant", "content": text}, "finish_reason": "stop"}],
            "usage": {"prompt_tokens": n_in, "completion_tokens": n_out, "total_tokens": n_in + n_out},
        }

    return api
