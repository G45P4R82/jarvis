"""
Teste de referência enviado pelo usuário.
Snippet original usando azure-identity + typesafe_sdk.

Como rodar (depois de instalar deps):
    source ../.env
    pytest -m live tests/test_azure_decision.py
"""
import pytest

pytest.importorskip("azure.identity", reason="azure-identity não instalado")
pytest.importorskip("typesafe_sdk", reason="typesafe_sdk não instalado")

pytestmark = pytest.mark.live

from azure.identity import DefaultAzureCredential, get_bearer_token_provider
from typesafe_sdk import Noul, TypeSafeClient

endpoint = "https://getter-ai-gateway-resource.services.ai.azure.com/providers/microsoft"
deployment_name = "Decision-1.1"
token_scope = "https://ai.azure.com/.default"

with DefaultAzureCredential() as credential:
    token_provider = get_bearer_token_provider(credential, token_scope)
    with TypeSafeClient(
        api_key=token_provider(),
        base_url=endpoint,
        model=deployment_name,
        timeout=60,
    ) as client:
        response = client.system_one(
            state="The payment integration still fails. Please help today.",
            questions={
                "urgent": Noul(instructions="Does this message convey urgency?")
            },
        )

print(f"\nProbability the message conveys urgency: {response.nouls['urgent'].noul:.1%}")
