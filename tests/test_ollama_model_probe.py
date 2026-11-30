from src.rag.llm import LLMConfig, OllamaLLM


class FakeOllamaClient:
    def __init__(self, models):
        self.models = models
        self.chat_options = None

    def list(self):
        return {"models": [{"model": name} for name in self.models]}

    def chat(self, **kwargs):
        self.chat_options = kwargs["options"]
        return [{"message": {"content": "Test answer"}}]


def test_model_probe_matches_ollamas_implicit_latest_tag():
    llm = OllamaLLM(LLMConfig(model="jobpulse-assistant"))
    llm._client = FakeOllamaClient(["jobpulse-assistant:latest"])

    assert llm.probe() is True


def test_model_probe_does_not_match_another_explicit_tag():
    llm = OllamaLLM(LLMConfig(model="jobpulse-assistant:latest"))
    llm._client = FakeOllamaClient(["jobpulse-assistant:custom"])

    assert llm.probe() is False


def test_generate_supplies_configured_options_to_ollama():
    llm = OllamaLLM(LLMConfig(model="jobpulse-assistant", num_predict=17))
    client = FakeOllamaClient(["jobpulse-assistant:latest"])
    llm._client = client

    answer = llm.generate("Hello")

    assert answer == "Test answer"
    assert client.chat_options["num_predict"] == 17
