# Como rodar o agente e gerar as evidências do TP5

Todos os comandos rodam a partir da **raiz do repositório** (`tp-05/`), no
terminal do Mac. O agente conversa com a API FastAPI **local** (`127.0.0.1:8000`),
então a API precisa estar no ar antes.

## 1. Subir a API local

Em um terminal, deixe a API rodando:

```bash
cd fastapi
python -m venv .venv && source .venv/bin/activate   # se ainda não tiver o venv
pip install -r requirements.txt
export JWT_SECRET="$(python -c 'import secrets; print(secrets.token_urlsafe(48))')"
uvicorn main:app --host 127.0.0.1 --port 8000
```

Confirme com `curl -s http://127.0.0.1:8000/health` em outro terminal
(resposta esperada: `{"status":"ok"}`).

As contas locais são as do `fastapi/database.db` (admin `admin`/`infnet`,
usuário `usuario2`/`teste123`).

## 2. Preparar o agente

Em outro terminal:

```bash
cd agente
python -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
export OPENAI_API_KEY="sua-chave"
```

## 3. Gerar a evidência da MEMÓRIA PERSISTENTE (rodar 2x)

O ponto da evidência é mostrar que o histórico **sobrevive entre execuções**.
A `SQLiteSession` grava tudo em `agente/memoria_agente.db`.

**Antes da primeira execução**, garanta que a memória está limpa:

```bash
rm -f memoria_agente.db
```

### Primeira execução

```bash
python agente_atendimento.py
```

No início do Cenário 1 o script imprime:

```
Itens já armazenados na memória persistente: 0
(Memória vazia — esta parece ser a primeira execução.)
```

e, ao final do Cenário 1, algo como `Itens na memória persistente ao final
desta execução: N`.

**Tire o print** mostrando essas duas linhas → salve em
`evidencias/tp5/06_memoria_execucao1.png`.

### Segunda execução (sem apagar o .db)

Rode o **mesmo comando de novo**, sem remover o `memoria_agente.db`:

```bash
python agente_atendimento.py
```

Agora o início do Cenário 1 deve imprimir:

```
Itens já armazenados na memória persistente: N   (N > 0)
(Execução anterior encontrada — o agente continua a mesma conversa, não começa do zero.)
```

**Tire o print** mostrando que a contagem começou em N > 0 →
`evidencias/tp5/07_memoria_execucao2.png`.

A diferença entre os dois prints (0 na 1ª, N>0 na 2ª) é a prova de que a
memória é persistente entre sessões.

## 4. Evidência da nova ferramenta `buscar_predicao`

Para exercitar a `buscar_predicao`, crie antes uma prediction pelo endpoint
e peça ao agente para consultá-la pelo id:

```bash
# cria uma prediction e anota o id (autentique com usuario2/teste123)
TOKEN=$(curl -s -X POST http://127.0.0.1:8000/auth/token \
  -d "username=usuario2" -d "password=teste123" | python3 -c 'import sys,json;print(json.load(sys.stdin)["access_token"])')
curl -s -X POST http://127.0.0.1:8000/predict -H "Authorization: Bearer $TOKEN" \
  -H "Content-Type: application/json" -d '{"texto":"meu ticket de teste"}'
```

Depois, dentro de uma conversa com o agente (ou adicionando um turno no
Cenário 1), peça: *"Consulte a predição de id 1"*. O print do bloco
`[Resultado da API de predição]` vira
`evidencias/tp5/08_buscar_predicao.png`.

> Observação: `memoria_agente.db` é um arquivo gerado em execução e está no
> `.gitignore`; ele não precisa ir pro repositório — o que vai são os prints.
