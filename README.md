# TransSergipe · Gestão de Frota de Caminhões (Tema 28)

Sistema para uma transportadora controlar **viagens, abastecimentos, multas e manutenção** dos
caminhões, com as regras garantidas pelo próprio **MySQL 8**, uma **API em Python (FastAPI)**, um
**front-end web** e um **robô de testes** que estressa o banco e dá uma nota de 0 a 100.

Diagrama do banco: `docs/diagrama/der.png`

## O problema

A notificação de multa chega semanas depois, só com a placa e o horário. A empresa tem 30 dias
para indicar quem dirigia (CTB, art. 257, §7º); se não indica, recebe outra multa de valor dobrado
(§8º). Sem um registro confiável de quem estava com cada caminhão, ninguém sabe quem indicar.
Além disso, ninguém confere o diesel contra a quilometragem e as revisões ficam para trás.

## O que dá para fazer no sistema

Em todas as telas (caminhões, motoristas, viagens, abastecimentos, multas e manutenções) é possível
**criar, consultar, editar e excluir**: os botões **Editar** e **Excluir** ficam em cada linha. Tudo
passa pela API e é gravado no MySQL, e as mesmas regras valem para criar e para editar. Algumas
exclusões são recusadas de propósito, para proteger o histórico:

- **Caminhão ou motorista com viagens, abastecimentos ou multas** não pode ser excluído. Edite e
  marque como **baixado** ou **desligado**.
- **Viagem que comprova o condutor de uma multa** não pode ser excluída. Exclua ou corrija a
  multa antes.
- **Manutenção aberta** excluída ou encerrada libera o caminhão automaticamente.

## O que o banco garante

| Regra | Como |
|---|---|
| Caminhão e motorista em uma viagem por vez (mesmo com várias pessoas cadastrando ao mesmo tempo) | gatilho + `SELECT ... FOR UPDATE` |
| CNH válida e da categoria certa (C, D ou E) | gatilho |
| Carga até o limite do caminhão; diesel até o tamanho do tanque | gatilhos |
| Odômetro nunca volta (inclusive em lançamentos retroativos) | gatilhos |
| Caminhão na oficina não sai em viagem | gatilhos de manutenção |
| Condutor da multa preenchido sozinho, pela viagem do horário da infração | gatilho |
| Valor, pontos e prazo da multa conforme o CTB | colunas calculadas + CHECK |
| Placa (antiga/Mercosul), CPF com dígitos verificadores, RENAVAM | CHECK + gatilho |

## Como rodar no Windows

1. **Requisitos:** MySQL 8.0 (já instalado) e [Python 3.10 ou mais novo](https://www.python.org/downloads/).
   Na primeira tela do instalador do Python, marque **"Add python.exe to PATH"**.
2. **Baixar o projeto:** clique em *Code → Download ZIP* aqui no GitHub e extraia, ou use o Git:
   ```
   git clone https://github.com/barretoarielboop/Frota_Empresa_Banco_Dados.git
   ```
3. **Abrir o PowerShell na pasta do projeto** (ajuste o caminho para onde você extraiu):
   ```
   cd C:\Users\SeuUsuario\Desktop\Frota_Empresa_Banco_Dados-main
   ```
4. **Instalar as bibliotecas** (só na primeira vez):
   ```
   py -m pip install -r requirements.txt
   ```
5. **Configurar a senha do MySQL:** crie o arquivo `.env` a partir do modelo e abra no Bloco de Notas:
   ```
   copy .env.example .env
   notepad .env
   ```
   Troque `sua_senha_aqui` pela senha do usuário `root` do seu MySQL, sem espaços, e salve
   (Ctrl+S). Se a senha tiver `#`, espaço ou aspas, coloque-a entre aspas simples:
   `MYSQL_PASSWORD='minha#senha'`.
6. **Criar o banco com 3 anos de dados de exemplo** (leva de 30 s a 2 min):
   ```
   py scripts/criar_banco.py
   ```
   No fim deve aparecer uma linha como
   `{'banco': 'frota', 'comandos_sql': 35, 'caminhoes': 40, 'motoristas': 70, 'viagens': 88102, ...}`.
   **Atenção:** este comando apaga e recria o banco `frota`; rode de novo só se quiser voltar aos
   dados de exemplo.
7. **Ligar o sistema:**
   ```
   py -m uvicorn app.main:app
   ```
   Quando aparecer `Uvicorn running on http://127.0.0.1:8000`, abra **http://localhost:8000** no
   navegador. Deixe o PowerShell aberto enquanto usa o sistema; para desligar, aperte **Ctrl+C**.
   A documentação da API fica em http://localhost:8000/docs.

Nas próximas vezes, basta abrir o PowerShell na pasta do projeto e repetir o passo 7.

### Já tinha criado o banco com uma versão anterior?

Depois de baixar uma versão nova do projeto, rode **uma vez**:
```
py scripts/atualizar_banco.py
```
Ele reinstala as regras (gatilhos, visões e índices) **sem apagar nenhum dado**. Sem isso, as
regras novas, como as de edição e exclusão, não valem no seu banco.

> No Linux ou Mac, troque `py` por `python3`.

### Problemas comuns

| Mensagem | Causa | Solução |
|---|---|---|
| `python : O termo 'python' não é reconhecido...` | Python fora do PATH | Use `py` no lugar de `python` (como nos comandos acima). Se `py --version` também falhar, reinstale o Python marcando **"Add python.exe to PATH"** e abra um PowerShell novo. |
| `uvicorn : O termo 'uvicorn' não é reconhecido...` | a pasta de programas do Python não está no PATH | Use `py -m uvicorn app.main:app`. |
| `No module named uvicorn` (ou `pymysql`, `fastapi`) | bibliotecas não instaladas | Rode `py -m pip install -r requirements.txt`. |
| `(1045, "Access denied for user 'root'@'localhost'")` | senha errada no `.env` | Confira a linha `MYSQL_PASSWORD=` no `.env`. Para testar a senha, abra o **MySQL 8.0 Command Line Client** no menu Iniciar. Se não lembrar a senha do `root`, veja abaixo. |
| `Can't connect to MySQL server on 'localhost'` | o MySQL está desligado | Abra **Serviços** do Windows, procure **MySQL80** e clique em **Iniciar**. |
| A página abre, mas aparece "Não foi possível carregar" | o banco `frota` ainda não existe | Rode o passo 6 (`py scripts/criar_banco.py`). |
| O banco aceita algo que deveria recusar (ex.: excluir viagem com multa) | banco criado com uma versão antiga das regras | Rode `py scripts/atualizar_banco.py`. |

**Sem a senha do `root`, mas com o MySQL Workbench entrando normalmente:** crie um usuário só para o
projeto. No Workbench, abra uma aba de consulta e rode:
```sql
CREATE USER 'frota'@'localhost' IDENTIFIED BY 'frota123';
GRANT ALL PRIVILEGES ON *.* TO 'frota'@'localhost';
```
Depois coloque no `.env`: `MYSQL_USER=frota` e `MYSQL_PASSWORD=frota123`. O acesso total é
necessário porque o sistema cria os bancos `frota` e `frota_teste` e as regras automáticas; use isso
apenas no seu computador.

Para ver o diagrama no MySQL Workbench: *Database → Reverse Engineer…* e escolha o banco `frota`.
Os scripts SQL (`sql/01_schema.sql`, `02_gatilhos.sql`, `03_views_indices.sql`) também rodam
direto no Workbench.

## Robô de testes

Na aba **Robô de Testes**, escolha a intensidade e clique em **Executar teste**. O robô recria um
banco separado (`frota_teste`), então **seus dados nunca são alterados**, e roda quatro etapas:

1. **Integridade:** 45 casos válidos e inválidos, cada um com o resultado esperado, mais um
   controle negativo que prova que o verificador reprova quando deve.
2. **Concorrência:** 10, 25 ou 50 usuários reservam o mesmo caminhão no mesmo instante (só um
   pode conseguir); disputa de motorista; corrida de odômetro; oficina × agendamento.
3. **Carga:** 8, 20 ou 40 usuários virtuais operando ao mesmo tempo; mede vazão e latência e, no
   fim, confere 9 regras nos dados gravados.
4. **Consultas e índices:** confere no `EXPLAIN` se as consultas críticas usam o índice e mede
   o tempo com e sem ele.

Os relatórios ficam no histórico (tabela `robo_execucao`) e em `evidencias/robo_*.json`.

## Testes automatizados

```
py -m pytest
```
São 77 testes (banco, API com criar/editar/excluir, robô e atualização do banco). Eles criam os bancos `frota_pytest` e `frota_teste`; o usuário
do MySQL precisa de permissão para criar bancos (o `root` tem).

## Estrutura

```
sql/            esquema, gatilhos, visões e índices (MySQL 8)
dados/          gerador de dados sintéticos + gabarito das anomalias plantadas
app/            API FastAPI (rotas, erros traduzidos) e o robô (app/robo/)
static/         front-end (HTML, CSS, JS puros)
tests/          pytest
evidencias/     relatórios do robô, capturas de tela, achados
docs/           diagrama ER, projeto e plano
```

Todos os dados são fictícios (nomes, CPFs válidos pelo algoritmo, placas).
A versão anterior em PostgreSQL está na branch `versao-postgresql`.
