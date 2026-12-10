
import asyncio
import os
import requests

from getpass import getpass
from pathlib import Path

from agents import (
    Agent,
    Runner,
    SQLiteSession,
    function_tool,
    ModelSettings,
)
from pydantic import BaseModel, Field

URL_API = "http://127.0.0.1:8000"

# Arquivo de memória persistente do agente (SQLiteSession).
# Fica ao lado deste script, independente do diretório de execução.
CAMINHO_MEMORIA = Path(__file__).resolve().parent / "memoria_agente.db"

token_jwt = None


# Modelo Pydantic para entrada da ferramenta de classificação
class EntradaClassificacao(BaseModel):
    texto: str = Field(
        min_length=1,
        max_length=5000,
        description="Mensagem do cliente para classificação"
    )


# Modelo Pydantic para entrada da ferramenta de busca de prediction
class EntradaBuscaPredicao(BaseModel):
    prediction_id: int = Field(
        ge=1,
        description="Identificador da prediction a ser consultada"
    )


# Autenticação na API
def autenticar():
    usuario = input("Usuário da API: ")
    senha = getpass("Senha da API: ")

    resposta = requests.post(
        f"{URL_API}/auth/token",
        data={
            "username": usuario,
            "password": senha
        },
        timeout=10
    )

    resposta.raise_for_status()

    return resposta.json()["access_token"]


# Ferramenta de classificação com Pydantic
@function_tool
def classificar_intencao(entrada: EntradaClassificacao) -> str:
    """Classifica a intenção da mensagem do cliente
    utilizando a API FastAPI."""

    resposta = requests.post(
        f"{URL_API}/classify",
        json=entrada.model_dump(),
        headers={
            "Authorization": f"Bearer {token_jwt}"
        },
        timeout=10
    )

    resposta.raise_for_status()

    resultado = resposta.json()

    print("\n[Resultado da API de classificação]")
    print(f"Intenção: {resultado['intencao']}")
    print(f"Probabilidade: {resultado['probabilidade']:.2%}")

    return resposta.text


# Ferramenta de busca de prediction com Pydantic
@function_tool
def buscar_predicao(entrada: EntradaBuscaPredicao) -> str:
    """Consulta uma prediction já registrada pelo identificador,
    utilizando a API FastAPI. Só retorna predictions do próprio
    usuário autenticado."""

    resposta = requests.get(
        f"{URL_API}/predictions/{entrada.prediction_id}",
        headers={
            "Authorization": f"Bearer {token_jwt}"
        },
        timeout=10
    )

    if resposta.status_code == 404:
        return "Prediction não encontrada para o usuário autenticado."

    resposta.raise_for_status()

    resultado = resposta.json()

    print("\n[Resultado da API de predição]")
    print(f"ID: {resultado['id']}")
    print(f"Texto: {resultado['texto']}")
    print(f"Intenção: {resultado['intencao']}")

    return resposta.text


# Agente com comportamento padrão
agente = Agent(
    name="Agente de Atendimento",
    instructions="""
    Você é um agente de atendimento ao cliente.

    Utilize a ferramenta classificar_intencao para
    analisar cada nova mensagem do cliente.

    Utilize a ferramenta buscar_predicao quando o
    cliente mencionar o identificador de uma predição
    anterior e quiser consultá-la.

    As possíveis intenções são:

    - Billing inquiry
    - Cancellation request
    - Product inquiry
    - Refund request
    - Technical issue

    Considere a classificação como uma informação
    auxiliar, pois o modelo pode cometer erros.

    Analise também o contexto da conversa.

    Responda de maneira educada, clara e objetiva,
    no mesmo idioma utilizado pelo cliente.

    Não invente informações sobre a empresa e não
    afirme ter realizado operações que não executou.
    """,
    tools=[classificar_intencao, buscar_predicao]
)


# Agente que encerra após executar a primeira ferramenta
agente_stop = agente.clone(
    name="Agente Stop On First Tool",
    tool_use_behavior="stop_on_first_tool"
)


# Agente com uso obrigatório da ferramenta de classificação
agente_forcado = agente.clone(
    name="Agente Tool Choice",
    model_settings=ModelSettings(
        tool_choice="classificar_intencao"
    ),
    reset_tool_choice=True
)


async def main():
    global token_jwt

    if not os.getenv("OPENAI_API_KEY"):
        print("Configure a variável OPENAI_API_KEY.")
        return

    token_jwt = autenticar()

    print("\nAutenticação JWT realizada com sucesso!")
    print("\n=== Agente de Atendimento - TP5 ===")

    # Sessão com memória persistente em arquivo .db.
    # O histórico sobrevive entre execuções: ao rodar o script uma
    # segunda vez, as mensagens da primeira execução continuam aqui.
    sessao = SQLiteSession("atendimento-cliente", str(CAMINHO_MEMORIA))

    itens_anteriores = await sessao.get_items()

    print(f"\nArquivo de memória: {CAMINHO_MEMORIA}")
    print(
        "Itens já armazenados na memória persistente: "
        f"{len(itens_anteriores)}"
    )

    if itens_anteriores:
        print(
            "(Execução anterior encontrada — o agente continua a "
            "mesma conversa, não começa do zero.)"
        )
    else:
        print("(Memória vazia — esta parece ser a primeira execução.)")

    mensagens = [
        "I would like to cancel my subscription.",
        "Will I receive a refund after cancellation?",
        "How can I contact technical support?"
    ]

    # Cenário 1: comportamento padrão com memória persistente
    print("\n=== CENÁRIO 1 - COMPORTAMENTO PADRÃO (MEMÓRIA PERSISTENTE) ===")

    for turno, mensagem in enumerate(mensagens, start=1):

        print(f"\n--- Turno {turno} ---")
        print(f"Cliente: {mensagem}")

        # A SQLiteSession carrega e grava o histórico automaticamente;
        # basta passar a nova mensagem, não a lista acumulada.
        resultado = await Runner.run(
            agente,
            input=mensagem,
            session=sessao
        )

        print(f"\nAgente: {resultado.final_output}")

    itens_finais = await sessao.get_items()
    print(
        "\nItens na memória persistente ao final desta execução: "
        f"{len(itens_finais)}"
    )

    # Cenário 2: stop_on_first_tool
    print("\n=== CENÁRIO 2 - STOP_ON_FIRST_TOOL ===")

    mensagem = mensagens[0]

    print(f"Cliente: {mensagem}")

    resultado = await Runner.run(
        agente_stop,
        input=mensagem
    )

    print(f"\nSaída final: {resultado.final_output}")

    # Cenário 3A: sem uso obrigatório da ferramenta
    mensagem = "Hello, how are you?"

    print("\n=== CENÁRIO 3A - SEM TOOL_CHOICE FORÇADO ===")
    print(f"Cliente: {mensagem}")

    agente_auto = agente.clone(
        name="Agente Tool Choice Automático",
        instructions=(
            "Você é um agente de atendimento ao cliente. "
            "Responda no mesmo idioma do cliente e utilize "
            "a ferramenta de classificação apenas quando necessário. "
            "Não invente informações sobre a empresa nem afirme "
            "ter realizado operações que não executou."
        ),
        model_settings=ModelSettings(
            tool_choice="auto"
        )
    )

    resultado = await Runner.run(
        agente_auto,
        input=mensagem
    )

    print(f"\nSaída final: {resultado.final_output}")

    # Cenário 3B: uso obrigatório da ferramenta
    print("\n=== CENÁRIO 3B - COM TOOL_CHOICE FORÇADO ===")
    print(f"Cliente: {mensagem}")

    agente_teste_forcado = agente_forcado.clone(
        instructions=agente_auto.instructions
    )

    resultado = await Runner.run(
        agente_teste_forcado,
        input=mensagem
    )

    print(f"\nSaída final: {resultado.final_output}")


if __name__ == "__main__":
    asyncio.run(main())
