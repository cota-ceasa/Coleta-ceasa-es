# PREÇO À VI$TA — app + coleta automática (CEASA-ES)

```
docs/                    app (PWA), publicado no GitHub Pages
coleta/run.py            baixar boletins -> banco -> padronizar -> docs/dados.json
coleta/ceasas/es.py      coletor da CEASA-ES (lê a tabela HTML do boletim)
coleta/ceasas/ba.py      coletor da CEASA-BA/Salvador (baixa os PDFs listados no portal da SDE)
coleta/ceasas/rj.py      coletor da CEASA-RJ (Cotação -> ano -> mês -> PDF do dia)
coleta/ceasas/pr.py      coletor da CEASA-PR: 5 unidades (página do ano -> unidade -> mês -> PDF do dia)
coleta/ceasas/sp.py      coletor da CEAGESP capital (formulário de cotações, todas as categorias por data)
coleta/ceasas/ce.py      coletor da CEASA-CE: Maracanaú, Cariri e Tianguá (PDF do dia por grupo; sem histórico no site)
coleta/ceasas/df.py      coletor da CEASA-DF/Brasília (PDF "Preço no Atacado" do dia; sem histórico no site)
coleta/ceasas/go.py      coletor da CEASA-GO/Goiânia (API pública do painel Cotações 2.0)
coleta/ceasas/ms.py      coletor da CEASA-MS/Campo Grande (planilha .xls do mês, uma aba por dia)
coleta/ceasas/mt.py      coletor da Central de Abastecimento de Cuiabá/MT (PDF semanal publicado pela SEAF)
coleta/ceasas/rn.py      coletor da CEASA-RN/Natal (PDF diário no Portal da Transparência)
coleta/ceasas/se.py      coletor da CEASA de Aracaju/SE (PDF semanal de preços médios da EMDAGRO, um boletim por dia)
coleta/ceasas/prohort.py arquivo aberto da Conab (ProhortDiario.txt): 20 praças sem coletor próprio (AL, MA, PB, TO, interior de SP...)
coleta/ceasas/pe.py      coletor da CEASA-PE/Recife (uma página HTML por grupo de produtos, todos os grupos)
coleta/ceasas/prohort.py inspeção do painel Prohort/Conab (unidades do interior da CEAGESP)
coleta/db.py             banco (Postgres via DATABASE_URL, ou SQLite local sem configurar nada)
coleta/exportar.py       banco -> dados.json
coleta/schema.sql        tabelas (criadas sozinhas)
.github/workflows/       agendamento e botão "Run workflow"
```

## Configurar no GitHub (uma vez, ~10 min)

1. **Banco grátis**: crie um projeto no [Neon](https://neon.tech) e copie a *connection string*
   (`postgresql://...?sslmode=require`). As tabelas são criadas sozinhas.
2. **Repositório**: crie um repositório **público** e envie todo o conteúdo desta pasta
   (incluindo a pasta oculta `.github`).
3. **Segredo**: Settings → Secrets and variables → Actions → *New repository secret*:
   nome `DATABASE_URL`, valor = a connection string.
4. **Pages**: Settings → Pages → Source: **GitHub Actions**.

## Primeira execução

1. Actions → **Coleta CEASA** → *Run workflow* com `discover = ES`.
   Baixe o artefato **saida** e confira `pagina.png` (o formulário apareceu? as datas foram listadas?).
2. Carga de vários dias: *Run workflow* com `inicio = 2026-08-24` e `max = 60`.
   Cada execução baixa até `max` boletins ainda não coletados (o log diz quantos faltam).
   **Repita até o log mostrar "0 boletins pendentes".** O que já foi coletado não é baixado de novo.
3. Depois disso o agendamento (todo dia, a cada 30 min das 05:00 às 12:00) busca só os boletins novos.
   O app é republicado a cada execução.

## Carga do histórico

Toda execução agendada faz a coleta normal e, com o tempo que sobra, baixa boletins antigos. Cada praça
avança sozinha, um ano por vez: ao completar 2024 passa para 2023, até 2022 (`CARGA_INICIO`). Um site fora
do ar só atrasa a própria praça (tabela `parametro`, chave `historico_inicio_<ID>`). 2021 não cabe em
1 GB sem compactar a tabela `cotacao`.

Limite do Neon (plano gratuito: 1 GB de banco, 5 GB/mês de transferência, 100 CU-horas/mês): a coleta
estima o próprio uso (tabela `uso_banco`, linha `[uso do Neon no mês]` no fim de cada log) e a carga
só continua enquanto transferência e compute estão abaixo de 85% do plano no mês
e o banco abaixo de 90% (922 MB). Para caber em 1 GB, as linhas brutas (texto lido de cada boletim) só ficam
guardadas por 90 dias (`DIAS_LINHAS_BRUTAS`); as cotações ficam todas. Para parar a carga: variável do repositório `CARGA_INICIO` = `parar`.

## Como funciona a conferência

- Linhas com número ou embalagem inválidos, mín > comum > máx, ou data do boletim diferente da
  pedida ficam no banco como `revisar` e **não vão para o app**; o log mostra quais.
- Produto que o app ainda não conhece **não é descartado**: aparece em "Outros" e o log lista
  `produtos novos`. Para dar o grupo certo, inclua o nome em `GRUPOS` (`coleta/gerar_dados.py`)
  e rode o workflow com `renormalizar` marcado (refaz tudo a partir das linhas guardadas, sem
  baixar de novo).
- Linha repetida no mesmo boletim (ex.: UVA RED GLOBE duas vezes): a 2ª aparece com " (2)".
- Embalagens novas (`CX 20 DZ`, `SC 25 KG`...) são reconhecidas pelo texto.

## Rodar no seu computador

```bash
pip install -r requirements.txt && python -m playwright install chromium
python -m coleta.run --ceasa ES --inicio 2026-10-01 --headed   # sem DATABASE_URL usa o arquivo coleta.db
python -m http.server -d docs 8000                              # app em http://localhost:8000
```

## CEASA-PR (5 unidades)

Curitiba (`CWB`), Maringá (`MGA`), Londrina (`LDA`), Foz do Iguaçu (`FOZ`) e Cascavel (`CVL`) aparecem
como praças separadas no app. A lista vem de `ceasa.pr.gov.br/Pagina/Cotacao-Diaria-de-Precos-<ano>`;
o PDF de cada dia é conferido pela data e pelo nome da unidade no cabeçalho (outro = `revisar`).
Flores e plantas ornamentais ficam de fora. Carga do ano: *Run workflow* com `inicio = 2026-01-02`,
repetindo até zerar os pendentes. Teste: `discover = CWB`.

## CEAGESP (São Paulo)

- **Capital** (`SP`): coleta Frutas, Legumes, Verduras, Diversos, Pescados e Orgânicos de cada data
  publicada (seg, qua e sex). O calendário do site só mostra os boletins recentes, mas o formulário aceita
  datas antigas: o coletor tenta todos os dias úteis do período (dia sem boletim custa 1 consulta e vira
  `sem_dados`). Carga de anos anteriores: *Run workflow* com `inicio = 2020-01-01` (por exemplo) e repita
  até zerar os pendentes.
  Flores ficam de fora; para incluir, defina `CEAGESP_GRUPOS="DIVERSOS,FLORES,FRUTAS,LEGUMES,ORGÂNICOS,PESCADOS,VERDURAS"`.
  Teste: *Run workflow* com `discover = SP` e confira `sp_resultado.html` no artefato.
- **Interior** (Ribeirão Preto, Campinas, Sorocaba etc.): a CEAGESP publica no painel Prohort da Conab.
  Rode *Run workflow* com `discover = PROHORT` e envie `saida/prohort/chamadas.json` para montar o coletor.

## Adicionar outra CEASA

Crie `coleta/ceasas/xx.py` herdando de `Coletor` (`datas()`, `capturar()`, `normalizar()`; veja `es.py`)
e registre em `coleta/ceasas/__init__.py`. Ela aparece sozinha no seletor de localidade do app.

## Agendamentos sempre ativos

O GitHub desativa os agendamentos de repositórios públicos sem commits por 60 dias. O workflow
**Manter repositório ativo** (`.github/workflows/manter-ativo.yml`) faz um commit pequeno no dia 1 de
cada mês (arquivo `.github/atividade.txt`), para a coleta nunca parar sozinha.

## Se der erro

- `formulário mudou` / `a lista de datas não carregou`: rode `discover` e confira `pagina.png`.
- Data ignorada: um boletim que falha mais de 10 vezes depois das 21:00 do seu dia não é mais tentado naquela
  praça (`MAX_FALHAS` e `HORA_ESPERADA` em `coleta/db.py`). Para tentar de novo, rode com `rebaixar` marcado,
  `inicio` na data e a praça em `ceasas`.
- `3 erros seguidos`: o site provavelmente está fora do ar; a próxima execução continua de onde parou.
- Site recusando o servidor do GitHub: rode no seu computador com `--headed` (mesmo comando acima),
  apontando `DATABASE_URL` para o mesmo banco.

## Runner no seu computador (CEASA-RJ)

O portal rj.gov.br bloqueia os servidores do GitHub. O Rio é coletado pelo workflow
**Coleta CEASA (computador local)**, que roda num *self-hosted runner* no seu PC
(todo dia, a cada 30 min das 05:15 às 11:45; o app é publicado pela coleta da nuvem 15 min depois).

1. GitHub → Settings → Actions → Runners → **New self-hosted runner** → escolha o sistema
   e rode os comandos mostrados (download + `config`). No `config`, quando pedir
   *labels*, digite `ceasa-local`.
2. Deixe rodando como serviço: Windows `./svc.cmd install` e `./svc.cmd start`
   (ou rode `run.cmd` / `./run.sh` numa janela). O PC precisa estar ligado nos horários.
3. Teste: Actions → **Coleta CEASA (computador local)** → *Run workflow* com `inicio`.

Segurança (repositório público): Settings → Actions → General → *Fork pull request
workflows* → **Require approval for all outside collaborators**. Os workflows deste projeto
não rodam em pull requests, então código de terceiros não executa no seu PC.

## Login no Firebase (celular + senha, em qualquer aparelho)

Sem configurar, o login fica só no aparelho (modo local). Com o Firebase (plano grátis Spark), o
cliente entra com **celular e senha**, sem e-mail. Por trás, o Firebase usa um e-mail interno
`tel-27999998888@cotasafra.app` que ninguém vê.

1. [Console do Firebase](https://console.firebase.google.com) → **Adicionar projeto** (pode escolher o projeto do Google Cloud que já existe).
2. **Authentication** → Começar → **E-mail/senha** → Ativar.
3. **Authentication → Configurações → Domínios autorizados** → adicionar `cota-ceasa.github.io`.
4. **Firestore Database** → Criar banco (região `southamerica-east1`) → aba **Regras** → colar `firestore.rules` → Publicar.
5. **Configurações do projeto → Seus apps → Web (</>)** → registrar o app → copiar o `firebaseConfig`
   para `docs/firebase-config.js` e preencher `WHATSAPP_SUPORTE`.

- **Clientes**: Authentication → Usuários (o celular aparece no e-mail interno). Nome e favoritos: Firestore → `usuarios`.
- **Excluir conta** (exigência da Play Store): o cliente faz sozinho em Configurações → *Excluir minha conta*
  (pede a senha; apaga `usuarios/{celular}` e o acesso). Página pública para a ficha da loja:
  `https://cota-ceasa.github.io/coleta-ceasa-es/excluir-conta.html` (pedido pelo WhatsApp para quem não tem acesso;
  nesse caso, apague o usuário em Authentication e o documento em Firestore → `usuarios`).
- **Esqueceu a senha** (chega pelo WhatsApp): Authentication → Usuários → procure `tel-<celular>` → ⋮ → **Excluir conta**.
  Peça para o cliente tocar em **Criar um acesso novo** com o mesmo celular. Os favoritos continuam.
