# Arquitetura do Sistema de Deploy Multiagente

## 1. Introdução

Este documento detalha a arquitetura do sistema de auto-push, que evoluiu para um robusto pipeline de deploy multiagente, agora formalmente identificado como **Push Agent (Orquestrador)**. O objetivo principal do sistema é automatizar e inteligentemente orquestrar o processo de integração contínua (CI) e entrega contínua (CD), desde a detecção de mudanças no código até o push final para o repositório, garantindo qualidade, consistência e conformidade com as práticas de versionamento semântico. As regras para a execução automática deste pipeline são agora explicitamente definidas no arquivo `.agents/AGENTS.md`, servindo como um guia para o comportamento dos agentes.

A arquitetura atual integra múltiplos "agentes" autônomos, cada um com uma responsabilidade específica, coordenados por um orquestrador central (o Push Agent). Essa abordagem visa aumentar a confiabilidade do deploy, automatizar tarefas repetitivas e incorporar inteligência artificial para decisões estratégicas, como o versionamento de releases e a geração de mensagens de commit. O sistema também incorpora melhorias para garantir sua robustez em diferentes ambientes operacionais, como a compatibilidade com a codificação UTF-8 em consoles do Windows, e agora oferece uma visão clara e imediata dos resultados dos testes através de relatórios HTML.

## 2. Visão Geral da Arquitetura

O sistema é concebido como um orquestrador que coordena uma série de agentes especializados. Cada agente é responsável por uma etapa específica do pipeline de deploy, garantindo modularidade e capacidade de extensão. A inteligência artificial, através da API do Google Gemini, é um componente central para a tomada de decisões e geração de conteúdo, e também para o diagnóstico proativo de problemas.

```
+---------------------+
|     Orquestrador    |
|   (agent_push.py)   |
+----------+----------+
           |
           | 1. Detecção de Mudanças (git diff inicial)
           |    e Staging Temporário
           |
+----------V----------+
| Agente de Testes    |<-----+   Pytest          |
|  (test_agent.py)    |      |   (Execução)      |
|                     |<-----+   Google Gemini   |
|                     |      |   (Diagnóstico))  |
|                     |      |   (Geração de     |
|                     |      |    Relatório HTML)|
+----------+----------+      +-------------------+
           |
           | 2. Validação de Código (com IA para diagnóstico)
           |    e Geração de Relatório de Testes HTML
           |
+----------V----------+
| Agente de Docs      |<-----+   Google Gemini   |
|  (doc_agent.py)     |      |   (Modelo GenAI)  |
+----------+----------+      +-------------------+
           |
           | 3. Atualização de Documentação (README.md, docs/architecture.md)
           |    e Re-staging de todas as mudanças
           |
+----------V----------+
| Agente de Version.  |<-----+   Google Gemini   |
| (via Orquestrador)  |      |   (Modelo GenAI)  |
+----------+----------+      +-------------------+
           |
           | 4. Decisão e Atualização da Versão (.version)
           |
+----------V----------+
| Agente de Commit    |<-----+   Google Gemini   |
| (via Orquestrador)  |      |   (Modelo GenAI)  |
+----------+----------+      +-------------------+
           |
           | 5. Commit e Push (Git)
           |
+----------V----------+
|  Repositório Remoto |
|      (GitHub)       |
+----------+----------+
           |
           | 6. Abertura do Relatório de Testes HTML
           |    (docs/test_report.html) no navegador
           |
           V
```

### 2.1. Componentes Principais

*   **Orquestrador (`agent_push.py`):** Renomeado de `auto_push.py` para melhor refletir seu papel como o agente principal de push e orquestração. É o coração do sistema, gerenciando o fluxo de execução completo, *invocando* os agentes externos em sequência, lidando com a lógica central de versionamento e interagindo diretamente com o Git para operações de commit e push. As diretrizes para a execução automática deste orquestrador e do pipeline são definidos no arquivo `.agents/AGENTS.md`. Em seus logs, ele agora se identifica explicitamente com o prefixo "[Push Agent]", aumentando a clareza do fluxo de execução. Implementa a lógica para determinar o tipo de incremento de versão (major, minor, patch) e gerar a mensagem de commit, utilizando a IA. Possui tratamento para forçar a codificação UTF-8 na saída do console, melhorando a compatibilidade em diferentes sistemas operacionais. **Após a conclusão do pipeline, ele tenta abrir o relatório de testes HTML gerado em `docs/test_report.html` preferencialmente no Microsoft Edge (em sistemas Windows), ou no navegador padrão como fallback, proporcionando feedback imediato sobre a qualidade do código.**
*   **Agente de Testes (`test_agent.py`):** Um agente externo invocado pelo orquestrador. Responsável por executar os testes automatizados do projeto (`pytest`). O pipeline só prossegue se todos os testes forem aprovados, garantindo a qualidade e estabilidade do código. **Agora, o agente de testes não só executa os testes, mas também gera um relatório detalhado em formato JUnit XML (`tests/report.xml`) e, subsequentemente, um relatório HTML visualmente rico (`docs/test_report.html`), utilizando as funções `generate_html_report` e `escape_html` para este propósito.** Em caso de falha, ele utiliza a API do Google Gemini para analisar os logs de erro e fornecer um diagnóstico resumido e sugestões de correção. A cobertura de testes foi expandida para incluir módulos críticos como o de autenticação (`tests/test_auth.py`), assegurando a robustão das funcionalidades centrais. **Novos testes foram adicionados para validar a flexibilidade e a robustez do sistema de autenticação, incluindo login por nome de usuário e tratamento de case-insensitivity e espaços em branco nos identificadores, para a nova funcionalidade de consulta comparativa de proventos (`tests/test_consulta_comparativa.py`), para o cálculo de crescimento percentual ano a ano e formatação (`tests/test_formatters.py`, abrangendo também a validação de tabelas HTML refinadas com scroll vertical fixo e sticky headers/footers — incluindo a robusta suíte para a tabela customizada de derivativos `test_build_derivativos_operacoes_table_html`, bem como gráficos Plotly para proventos dolarizados em `views/proventos_resumo.py`, e os novos componentes de ranking de pagadores em `views/proventos_ranking.py`), para o teste de integração de Crescimento Patrimonial (`tests/test_crescimento_patrimonial.py`), elevando a suíte para mais de 35 testes robustos. Novas suítes e testes continuam incorporados cobrindo web scraping da VG Research (`tests/test_vg_research.py`), automação de preços, calendário de fim de mês, o serviço robusto de opções e derivativos (PUTs e CALLs) em `tests/test_opcoes_net_service.py`, além de suítes dedicadas ao controle de rollover e limitação temporal de proventos (`tests/test_dividends_rollover.py`), incluindo validações estritas de diálogos de adição de ativos na view histórica (`test_proventos_historico_add_ativo_dialog_has_cancel_button` via Streamlit AppTest).**
*   **Agente de Documentação (`doc_agent.py`):** Um agente externo invocado pelo orquestrador. Encarregado de atualizar e/ou criar diversos arquivos de documentação do projeto (como `README.md`, `docs/architecture.md`, `docs/manual_do_usuario.md` e outros guias), baseando-se nas mudanças de código. Este agente assegura que a documentação esteja sempre sincronizada com o estado atual do software, utilizando a inteligência artificial para gerar e integrar o conteúdo de forma contextual, agora com diretrizes contextuais específicas para cada arquivo (e.g., perspectiva técnica para `architecture.md`, manual de usuário leigo) que guiam a IA na geração de conteúdo mais preciso e direcionado.
*   **Agente de Versionamento (Lógica `determine_version_increment` e `increment_version` no Orquestrador):** A função `determine_version_increment` utiliza a inteligência artificial (Google Gemini) para analisar o `git diff` das alterações de código *originais* (antes da geração de documentação) e decidir qual parte do versionamento semântico (`major`, `minor`, `patch`) deve ser incrementada. Em caso de falha da IA ou chave de API não configurada, o incremento padrão é `patch`. A função `increment_version` então aplica esta decisão, realizando incrementos `major` e `minor` que resetam as partes seguintes (ex: `1.2.3` com `minor` vira `1.3.0`). Ele também inicializa o arquivo `.version` para "1.0.0" se não existir.
*   **Agente de Geração de Mensagem de Commit (Função `generate_commit_message` no Orquestrador):** Emprega a inteligência artificial (Google Gemini) para gerar mensagens de commit claras e concisas. A mensagem é formatada para iniciar obrigatoriamente com a nova versão do projeto (ex: `[vX.Y.Z] Adiciona...`), baseando-se no `git diff` *completo* (incluindo as alterações de código, documentação e versão).
*   **Integração com Git:** A comunicação com o sistema de controle de versão é feita através de comandos `subprocess`, utilizando `text=True`, `encoding='utf-8'` e `errors='replace'` para garantir operações como `add`, `diff`, `commit` e `push` com robustez de codificação em diferentes sistemas operacionais.
*   **Serviço de Geração de Relatório Executivo (`services/executive_report_service.py`):** Este é um serviço responsável por orquestrar a geração de relatórios executivos personalizados em formato PDF. Utiliza o banco de dados PostgreSQL para buscar dados do portfólio do usuário, `pandas` para manipulação de dados, `ReportLab` para a renderização do PDF e a API do Google Gemini para aprimorar a análise com inteligência artificial. Suas funções incluem a inferência do perfil de risco e objetivo do investidor, análise de ativos sob pressão ou com desconto e a geração de uma narrativa macroeconômica dinâmica e estratégica, oferecendo insights preditivos. **Aprimorado para coletar os `total_aportes_ano` (os aportes líquidos do ano corrente, considerando compras e vendas) para inclusão nos KPIs do relatório, e a lógica de análise de ativos sob pressão agora lida dinamicamente com símbolos de moeda (R$ ou U$) para melhor precisão em portfólios multi-moeda. A busca de proventos provisionados, essencial para a análise preditiva do fluxo de caixa e o preenchimento de dados de ativos, é realizada de forma concorrente utilizando multi-threading, otimizando o tempo de execução e a performance do sistema.**
*   **Gerenciamento de Ativos e Preços de Referência (`db/ativos_precos.py`):** Um módulo no diretório `db/` dedicado à persistência e manipulação de uma tabela de ativos e seus preços de referência (preço teto, preço justo) e mercado, que pode ser importada e gerenciada pelo administrador. Inclui a função `upsert_ativos_precos_batch` para inserção ou atualização em lote de registros. **A função `get_all_ativos_precos()` ordena os registros alfabeticamente apenas pelo código do ativo, em vez de por mercado e código.** Adicionalmente, foi introduzida a função `update_user_assets_from_ativos_precos()`, que permite ao administrador aplicar globalmente os `price_ceiling`, `fair_value` e `currency` dos ativos armazenados nesta tabela de referência a todos os ativos de todos os usuários do sistema. A moeda (`currency`) é definida dinamicamente com base no `mercado` do ativo (USD para EUA, BRL para Brasil), garantindo consistência e padronização dos dados do portfólio.
*   **Serviço de Web Scraping VG Research (`vg_research_service.py`):** Um serviço dedicado a automatizar a extração de dados de preços de referência (Preço Teto, Preço Justo) das carteiras da plataforma VG Research. Este serviço gerencia:
    *   **Autenticação:** Realiza login na plataforma da VG Research, incluindo a obtenção e submissão de tokens CSRF. As credenciais são obtidas de forma segura a partir de `st.secrets`, variáveis de ambiente (`.env`) ou de um arquivo local `vg_credentials.json` (ignorado pelo Git).
    *   **Web Scraping:** Navega até a página de carteiras VG VIP e utiliza `BeautifulSoup` para analisar o HTML.
    *   **Extração de Dados:** Identifica e extrai os códigos dos ativos, seus respectivos Preços Teto e Preços Justo de múltiplas tabelas HTML, tratando diferentes formatos e priorizando dados de carteiras principais em caso de duplicidade. **Adicionalmente, uma regra de negócio calcula automaticamente o Preço Justo como 120% do Preço Teto (arredondado para duas casas decimais) para ativos onde o Preço Justo não é explicitamente coletado do site (valor <= 0.0), mas um Preço Teto existe (valor > 0.0).**
    *   **Detecção de Mercado:** Infere o mercado (Brasil ou EUA) do ativo com base nos símbolos de moeda presentes no texto dos preços.
    *   **Integração:** Os dados extraídos são retornados em formato de lista de dicionários, prontos para serem persistidos no banco de dados através da função `db.upsert_ativos_precos_batch`.
    *   Utiliza `curl_cffi` para simular requisições de navegador (impersonate Chrome), aumentando a robustez do scraping.
*   **Serviço de Derivativos e Opções (`opcoes_net_service.py`):** Módulo especializado na integração autenticada com o portal `opcoes.net.br` e cálculos analíticos avançados de opções (Cash-Secured PUTs e Lançamento Coberto de CALLs). Suas principais responsabilidades incluem:
    *   **Calendário B3 e Vencimentos:** Cálculo preciso das datas de vencimento mensal de opções na B3 (terceira sexta-feira útil do mês), com tratamento automático de feriados oficiais da B3/ANBIMA (via biblioteca `holidays`), além do mapeamento oficial das letras das séries de CALL (Jan=A ... Dez=L) e PUT (Jan=M ... Dez=X).
    *   **Sessão Autenticada e Credenciais:** Autenticação via `curl_cffi` (impersonate Chrome) utilizando credenciais obtidas de `st.secrets` ou variáveis de ambiente (`OPCOES_NET_CPF`, `OPCOES_NET_PASSWORD`), permitindo acesso direto às gregas (Delta, Volatilidade Implícita) sem borrões de imagem (*volblur*).
    *   **Consulta Multi-Vencimento em Lote:** Consulta otimizada por ativo com suporte a retries e backoff exponencial para contornar limites de taxa (HTTP 429).
    *   **Enriquecimento Intraday B3 (`fetch_b3_instrument_quote`, `fetch_b3_quotes_batch`, `enrich_options_with_b3_intraday`):** Integração direta com a API pública da B3 (`cotacao.b3.com.br`) para consultar cotações intraday (com atraso padrão de ~15 min) de ações e opções em paralelo via `ThreadPoolExecutor`. Realiza a seleção inteligente de candidatos (`_select_b3_enrichment_candidates` cobrindo PUTs e CALLs OTM), atualiza o spot das ações, sobrepõe o preço de fechamento com o último preço negociado no pregão atual e recalcula o Delta intraday através do modelo Black-Scholes para maior precisão operacional.
    *   **Fallbacks Analíticos (Black-Scholes):** Implementação de inversão numérica do modelo Black-Scholes para estimar volatilidade implícita e Delta tanto para PUTs (`bs_put_delta_from_price`) quanto para CALLs (`bs_call_delta_from_price`), caso o portal retorne o campo Delta em branco.
    *   **Filtros Inteligentes e Seleção de Prêmios (`select_best_puts` e `select_best_calls`):** Filtra opções OTM estritamente dentro da tolerância de Delta máximo (ex.: `|Delta| <= 0.15` para PUTs ou `Delta <= 0.15` para CALLs), valida negócios recentes, calcula lotes múltiplos de 100 com base no capital informado (ou na custódia de ações da carteira para CALLs, com trava opcional de Preço Médio `Strike >= PM`) e ordena as oportunidades pelo maior prêmio estimado e retorno percentual.
*   **Interface Administrativa de Gestão de Ativos e Preços (`views/admin_import_precos.py`):** Uma view Streamlit que fornece uma interface gráfica para o administrador gerenciar as informações de preços de referência dos ativos. **Esta view foi refatorada para remover a funcionalidade de upload de arquivos CSV, centralizando a obtenção de dados através de um botão "Buscar preços" que aciona o `vg_research_service` para buscar automaticamente os preços de referência da VG Research.** Os dados são salvos no banco de dados via `db.upsert_ativos_precos_batch`. A interface permite visualizar os dados importados com filtros e oferece a opção de limpar a tabela. Foi aprimorada com a adição de um botão e um diálogo de confirmação que permitem ao administrador acionar a função `update_user_assets_from_ativos_precos()` para atualizar de forma centralizada os preços teto, preços justos e moedas de referência dos ativos em todas as carteiras dos usuários. Os nomes das colunas de preços na exibição de registros foram simplificados, e a coluna `Mercado` foi removida da visualização, com a ordenação da tabela passando a ser exclusivamente por `Código` do ativo.
*   **Interface de Derivativos e Scanner de PUTs/CALLs (`views/derivativos.py`, `views/derivativos_futuros.py` e componentes HTML):** Módulo de interface que expande o controle de derivativos da aplicação. **A view principal (`views/derivativos.py`) foi estruturada em abas para contas autorizadas (inicialmente restritas ao `user_id = 1`), dividindo-se entre a gestão tradicional de operações (`📋 Minhas Operações`, renderizada através da função otimizada `build_derivativos_operacoes_table_html` com suporte a scroll vertical controlado, sticky headers/footers e interatividade via `render_clickable_table`) e o avançado scanner de derivativos futuros (`🎯 Derivativos Futuros`). O componente `views/derivativos_futuros.py` consome dinamicamente as ações ativas da carteira do usuário, permitindo alternar instantaneamente entre estratégias de venda coberta de PUT e lançamento coberto de CALL, configurando em tempo real o capital disponível (ou exigência de Strike ≥ Preço Médio), o Delta máximo e o filtro de liquidez. Através de requisições assíncronas ao `opcoes_net_service`, exibe cartões de resumo executivo e tabelas interativas estilizadas (`build_derivativos_futuros_table_html`) com o comparativo de prêmios, retornos percentuais, distâncias do spot e indicadores de fonte de cálculo (site vs. Black-Scholes).** A interface também exibe indicadores visuais detalhados diferenciando cotações intraday da B3 e preços de fechamento, além de notas explicativas sobre as fontes de dados utilizadas.
*   **Interface de Histórico e Gestão de Proventos (`views/proventos_historico.py`):** View especializada na listagem, edição e salvamento manual/automatizado de proventos, incorporando modais estruturados (e.g., `dialog_adicionar_ativo`) com botões de confirmação e cancelamento dedicados e validados via suítes de testes de interface Streamlit.
*   **API do Google Gemini:** Utilizada como o motor de inteligência artificial generativa para:
    *   Análise de `git diff` para decisão de versionamento (`major`, `minor`, `patch`).
    *   Geração de mensagens de commit.
    *   Criação/atualização de documentos (no `doc_agent.py`).
    *   Diagnóstico e sugestão de correção para falhas em testes (no `test_agent.py`).
    *   Análise do portfólio do investidor, inferência de perfil e objetivo, e geração de narrativas macroeconômicas e recomendações estratégicas para o Relatório Executivo (no `services/executive_report_service.py`).

## 3. Fluxo de Execução do Pipeline Multiagente

O orquestrador (`agent_push.py`) executa as seguintes etapas para cada deploy:

1.  **Detecção Inicial de Mudanças e Staging Temporário:**
    *   O sistema primeiro adiciona todas as modificações atuais ao *staging area* (`git add .`) para uma análise preliminar.
    *   Em seguida, gera um `git diff --cached` para identificar as alterações pendentes. Este `diff` inicial é crucial para as análises subsequentes da IA (para versionamento) e para o Agente de Documentação.
    *   Se não houver mudanças detectadas, o processo é abortado.
2.  **Invocação do Agente de Testes (`test_agent.py`):**
    *   O orquestrador invoca o `test_agent.py` de forma síncrona.
    *   O `test_agent.py` executa a suíte de testes (`pytest`), **com a opção `--junitxml=tests/report.xml` para gerar um arquivo XML de resultados.**
    *   **Após a execução dos testes, o `test_agent.py` processa este arquivo XML e gera um relatório HTML completo (`docs/test_report.html`), que oferece uma visão detalhada e formatada dos resultados dos testes, incluindo sumarização e pormenores de cada caso de teste.**
    *   Se os testes falharem (código de retorno diferente de zero), o `test_agent.py` utiliza a IA para diagnosticar a falha e o pipeline é interrompido imediatamente, reportando o erro e o diagnóstico da IA.
    *   Se os testes forem aprovados, o pipeline continua, garantindo a qualidade do código.
3.  **Invocação do Agente de Documentação (`doc_agent.py`):**
    *   O orquestrador invoca o `doc_agent.py`.
    *   O `doc_agent.py` utiliza o `git diff` inicial para analisar as alterações de código e, com o auxílio da IA, atualiza ou gera diversos arquivos de documentação, incluindo `README.md`, `docs/architecture.md` e outros guias ou manuais (ex: `docs/manual_do_usuario.md`). Para cada tipo de documento, o agente recebe diretrizes contextuais explícitas que orientam a IA a focar na perspectiva e público-alvo apropriados.
    *   Se o agente de documentação reportar falha, o pipeline é abortado.
4.  **Re-staging e Recálculo do Diff Completo:**
    *   Após a potencial atualização da documentação pelo `doc_agent.py`, todas as mudanças (incluindo quaisquer novos ou modificados arquivos de documentação) são novamente adicionadas ao *staging area* (`git add .`).
    *   Um novo `git diff --cached` completo é gerado, que agora reflete todas as alterações, incluindo as da documentação e quaisquer outros arquivos modificados por agentes. Este `diff` completo será usado para a geração final da mensagem de commit.
5.  **Decisão de Versionamento (Agente de Versionamento - no Orquestrador):**
    *   O `git diff` **inicial** (focado nas alterações de código antes da geração da documentação) é enviado à API do Google Gemini através da função `determine_version_increment`.
    *   A IA classifica as mudanças como `major`, `minor` ou `patch` com base nas diretrizes do Versionamento Semântico.
    *   Se a chave de API não estiver disponível ou a IA falhar na determinação, o incremento padrão é `patch`.
6.  **Atualização da Versão:**
    *   O arquivo `.version` é lido. Se não existir, é criado com a versão inicial "1.0.0".
    *   A versão é então incrementada (`major`, `minor` ou `patch`) conforme a decisão da IA. Incrementos `major` e `minor` resetam as partes seguintes (ex: `1.2.3` com `minor` vira `1.3.0`).
    *   O arquivo `.version` atualizado é adicionado ao *staging area*.
7.  **Geração da Mensagem de Commit (Agente de Geração de Mensagem de Commit - no Orquestrador):**
    *   O `git diff` **completo** (incluindo documentação e atualização de versão) e a nova versão são enviados à API do Google Gemini através da função `generate_commit_message`.
    *   A IA gera uma mensagem de commit em português, concisa e formatada, iniciando obrigatoriamente com a nova versão (ex: `[vX.Y.Z] Adiciona...`).
8.  **Commit das Alterações:**
    *   Um `git commit` é realizado com a mensagem gerada pela IA, contendo a nova versão do projeto.
9.  **Push para o Repositório Remoto:**
    *   Finalmente, um `git push origin master` é executado para enviar todas as mudanças (código, documentação, atualização de versão) para o repositório remoto.
10. **Abertura do Relatório de Testes (no Orquestrador):**
    *   Após o push bem-sucedido, o orquestrador verifica a existência do relatório HTML de testes (`docs/test_report.html`).
    *   Se o relatório for encontrado, ele tenta abri-lo automaticamente. Em sistemas Windows, o sistema prioriza a abertura no **Microsoft Edge** através de um comando `subprocess.Popen` com `start msedge`.
    *   Caso a abertura no Microsoft Edge falhe, ou em outros sistemas operacionais, o orquestrador tenta abrir o relatório no navegador padrão do sistema, oferecendo um feedback visual e instantâneo sobre a saúde do projeto após o deploy.

## 4. Tecnologias e Ferramentas

*   **Python:** Linguagem principal para o desenvolvimento do orquestrador e dos agentes.
*   **Git:** Sistema de controle de versão utilizado para gerenciar o código-fonte e as operações de deploy. **É também integrado com pipelines de Integração Contínua/Entrega Contínua (CI/CD) via GitHub Actions (`.github/workflows/sync_proventos.yml`), com as ações de checkout e configuração de ambiente Python mantidas atualizadas, e configurado com secrets para suporte a banco de dados, credenciais da VG Research (`VG_RESEARCH_EMAIL`, `VG_RESEARCH_PASSWORD`), credenciais de derivativos (`OPCOES_NET_CPF`, `OPCOES_NET_PASSWORD`) e credenciais SMTP (`SMTP_EMAIL`, `SMTP_PASSWORD`) para envio de alertas automatizados de falhas. O agendamento de tarefas críticas, como a sincronização diária de proventos provisionados e a rotina mensal de ativos e preços, é estruturado para otimizar sua execução e mitigar atrasos na fila do GitHub Actions.**
*   **Google Gemini API (GenAI):** Plataforma de inteligência artificial generativa, utilizada para análise de `git diff`, geração de commits, atualização de documentação, diagnóstico de falhas em testes e suporte ao Relatório Executivo.
*   **`yfinance` (Yahoo Finance API Wrapper):** Biblioteca Python utilizada para buscar cotações de mercado em tempo real e dados históricos de ativos, implementando estratégias robustas de fallback (`fast_info`, `yf.download`) e busca em lote para indicadores e dividend yields.
*   **Banco Central do Brasil (BCB) SGS API:** Utilizada para buscar dados históricos de séries temporais com paginação automática e suporte a múltiplos formatos de data.
*   **Pytest (com Streamlit AppTest):** Framework de testes unitários, de integração e de UI em Python, complementado por suítes robustas cobrindo autenticação, comparativos de proventos, relatórios de crescimento patrimonial (`tests/test_formatters.py`, com validação estrita de geração de tabelas HTML limpas, suporte a scroll vertical controlado e elementos fixos como `position: sticky`, além das suítes dedicadas `test_build_derivativos_operacoes_table_html`, `tests/test_opcoes_net_service.py`, `tests/test_dividends_rollover.py` validando o controle de rollover temporal de proventos, e testes de diálogos de interface como `test_proventos_historico_add_ativo_dialog_has_cancel_button`), importação de preços, web scraping da VG Research, componentes visuais e gráficos (`views/proventos_resumo.py`, `views/proventos_ranking.py`).
*   **SQLite / PostgreSQL (`psycopg2`):** Bancos de dados para persistência local e relacional (produção), com suporte a conexões efêmeras otimizadas para ambientes serverless (ex: Neon.tech Auto-Suspend).
*   **`python-dotenv`:** Gerenciamento de variáveis de ambiente, variáveis de configuração do sistema e credenciais sensíveis (VG Research e opções).
*   **`subprocess`:** Execução de comandos externos e abertura de aplicativos no sistema operacional.
*   **`pandas` / `plotly`:** Manipulação de dados financeiros e renderização de gráficos interativos na interface Streamlit.
*   **`Streamlit`:** Framework para construção da interface de usuário interativa do sistema de investimentos, com suporte a cache de dados otimizado (`st.cache_data`) e testes de componentes via `streamlit.testing.v1`.
*   **`ReportLab`:** Biblioteca para geração programática de relatórios executivos profissionais em formato PDF.
*   **`BeautifulSoup` / `curl_cffi` / `requests`:** Ferramentas essenciais no `vg_research_service.py` e `opcoes_net_service.py` para realizar web scraping resiliente com simulação de navegador (Chrome impersonate), submissão de tokens de segurança, extração de dados tabulares de plataformas externas e consultas intraday de cotações diretamente na API pública da B3.

## 5. Princípios de Design

*   **Automação Inteligente:** Redução da intervenção manual em tarefas de deploy e rotinas de infraestrutura e dados. **A arquitetura inclui uma rotina mensal automatizada (`run_monthly_ativos_precos_sync` em `sync_job.py`) executada no último dia de cada mês (ou forçada via `--force-vg-precos`), que aciona o web scraping da VG Research, atualiza a base de preços de referência e propaga as alterações para todos os usuários do sistema. Em caso de falha em qualquer etapa, um e-mail HTML detalhado de alerta é disparado automaticamente para o administrador através da função `send_vg_precos_error_email`.**
*   **Qualidade Assegurada:** Integração de etapas obrigatórias de testes unitários e de integração com pytest, relatórios HTML de testes, e validações estritas de custódia e integridade de dados financeiros.
*   **Documentação Contínua e Versionamento Semântico:** Atualização automatizada de documentação e aplicação de regras de SemVer guiadas por IA.
*   **Modularidade, Extensibilidade e Resiliência:** Arquitetura desacoplada baseada em serviços e agentes especializados. **O sistema implementa tratamento de exceções robusto em tarefas em segundo plano e cron jobs, protegendo operações críticas de propagação de dados em massa contra falhas parcialmente distribuídas ou de serviços de terceiros.**
*   **Segurança:** Gerenciamento seguro de segredos e credenciais via variáveis de ambiente, `st.secrets` e arquivos dedicados ignorados pelo controle de versão (`vg_credentials.json`).

## 6. Considerações Futuras

*   Implementação de *rollbacks* automatizados em caso de falha no pós-deploy.
*   Suporte para múltiplos branches além do `master`.
*   Relatórios mais detalhados sobre o desempenho dos agentes e o resultado do pipeline.
*   Adição de mais agentes especializados (ex: Agente de Linting, Agente de Segurança, Agente de Deploy em Ambiente).

## 7. Componentes e Fluxo de Dados da Aplicação Principal

Esta seção descreve a arquitetura de módulos chave da aplicação principal, focando no fluxo de dados, consistência e automações de segundo plano (como a rotina mensal de sincronização de ativos e preços).

### 7.1. Gerenciamento de Usuários e Consistência de Dados
*   Gerenciamento centralizado em `db/auth.py` com suporte a autenticação por e-mail ou nome de usuário (case-insensitive e tolerante a espaços em branco).
*   Interface administrativa e fluxos de autenticação desacoplados e estruturados com formulários Streamlit para melhor previsibilidade de estado.

### 7.2. Rotina Mensal Automatizada de Ativos e Preços (`sync_job.py` e `services.py`)
*   **Verificação de Fim de Mês:** A função `is_last_day_of_month(now_sp)` avalia se o ciclo atual (considerando o fuso de São Paulo e uma tolerância de atraso de até 6 horas após a meia-noite para execuções em fila no GitHub Actions) corresponde ao último dia do mês corrente (28, 29, 30 ou 31).
*   **Pipeline de Sincronização Mensal (`run_monthly_ativos_precos_sync`):**
    1.  Executa o web scraping da VG Research (`fetch_vg_research_prices`) para capturar preços teto e justos atualizados.
    2.  Persiste os dados em lote na tabela de referência `ativos_precos` via `db.upsert_ativos_precos_batch`.
    3.  Propaga globalmente os novos preços de referência e moedas (`price_ceiling`, `fair_value`, `currency`) para as carteiras de todos os usuários cadastrados através de `db.update_user_assets_from_ativos_precos()`.
*   **Mecanismo de Alerta por E-mail (`send_vg_precos_error_email`):** Caso ocorra qualquer falha ou exceção em qualquer uma das etapas da rotina mensal, um e-mail estruturado em HTML contendo a etapa da falha, timestamp, traceback detalhado e instruções de mitigação é enviado de forma síncrona para o administrador (`ALERT_EMAIL_VG_PRECOS`), garantindo visibilidade operacional imediata sem comprometer o restante do sistema.

### 7.3. Utilitários de Formatação, Indicadores de Crescimento e Componentes Visuais (`utils/formatters.py`, `views/geral.py`, `views/proventos_resumo.py` e `views/proventos_ranking.py`)
*   **Crescimento YoY (`compute_yoy_growth_pct`):** Módulo utilitário especializado em computar a variação percentual ano a ano (YoY) para séries temporais financeiras e de proventos ordenadas cronologicamente. Retorna de forma segura `0.0` para períodos iniciais ou divisões por base nula/negativa.
*   **Formatação Padrão Brasil (`format_growth_pct`):** Formata valores percentuais sob o padrão monetário/numérico nacional (ex.: `+250,00%`, `-12,50%`, `0,00%`), contemplando sinalizador explícito e suporte nativo ao modo privacidade (`hide_values=True`, renderizado como `••••••`).
*   **Tabelas HTML Refinadas com Scroll Vertical Controlado (`views/geral.py`, `views/derivativos.py` e `views/derivativos_futuros.py`):** As funções de construção de tabelas interativas e modulares implementam renderização HTML limpa e otimizada (sem quebras de linha que interfiram no parser do Streamlit) com suporte nativo a scroll vertical customizável (`overflow-y: auto; max-height: <px>`) e cabeçalhos/rodapés fixos (`position: sticky; top: 0;` e `position: sticky; bottom: 0;`), assegurando excelente usabilidade e legibilidade em portfólios densos.
*   **Seção de Proventos Dolarizados (`views/proventos_resumo.py` e renderização em `views/proventos.py`):** Módulo dedicado à construção programática da seção de proventos dolarizados (Stocks e REITs), estruturada em layout responsivo de duas colunas:
    *   **Tabela HTML Compacta (`build_proventos_dolarizados_table_html`):** Gera marcação HTML otimizada em string contínua, com alinhamento preciso, badges dinâmicos baseados no crescimento anual, destaque visual automático para o ano recorde de recebimentos, cálculo automático de total acumulado e suporte completo ao modo de privacidade.
    *   **Gráfico Interativo Plotly (`build_proventos_dolarizados_chart`):** Constrói visualizações em barras modernas (`go.Figure`) utilizando o mecanismo Plotly, destacando o ano de pico em verde esmeralda, distinguindo períodos passados de anos futuros parciais e tratando textos de *hover* e rótulos externos de forma segura e responsiva.
*   **Ranking de Pagadores Modularizado (`views/proventos_ranking.py`):** Subsistema dedicado à análise de concentração de proventos por ativo em anos específicos, desacoplado em componentes robustos:
    *   **Tabela HTML de Ranking (`build_ranking_pagadores_table_html`):** Renderiza marcação HTML compacta sem quebras de linha indesejadas, incorporando badges de pódio estilizados para os três primeiros colocados, cálculo automático da participação percentual (`Part. %`), destaque dinâmico para o maior pagador e rodapé consolidado.
    *   **Gráfico de Barras Horizontal Plotly (`build_ranking_pagadores_chart`):** Constrói visualizações horizontais de alta legibilidade (`go.Figure` com eixo invertido), prevenindo sobreposição de rótulos e aplicando coloração destacada para o líder do ranking.
    *   **Seção Consolidada (`render_ranking_pagadores_section`):** Orquestra a exibição em duas colunas responsivas integrando a tabela compacta estilizada e o gráfico horizontal de barras.
*   **Resumos Anuais Integrados (`views/proventos.py` e `views/proventos_resumo.py`):** As views de proventos locais e globais consomem nativamente o indicador `Cresc %`, a tabela HTML customizada e o gráfico de barras modularizado através de suas respectivas funções unificadas.

### 7.4. Regras de Sincronização e Limitação Temporal de Proventos (`db/dividends.py` e `sync_job.py`)
*   **Controle Dinâmico do Ano Máximo de Sincronização (`get_max_sync_proventos_year`):**
    *   De janeiro a novembro (`now.month < 12`), o sistema limita a sincronização e criação automática de registros na tabela `proventos` estritamente até o ano corrente (`now.year`).
    *   A partir de 1º de dezembro (`now.month == 12`), o teto de sincronização é expandido para incluir o ano posterior ao corrente (`now.year + 1`), permitindo o processamento e projeção de pagamentos de início de ano novo calculados na base de provisionados.
    *   **Proteção contra horizontes distantes:** A regra bloqueia explicitamente a geração prematura de registros para dois ou mais anos à frente (ex.: impedir registros para 2028 processados em dezembro de 2026), mitigando inconsistências em projeções de longo prazo e mantendo a integridade do fluxo de caixa previsto.
*   **Sanitização em Jobs Automatizados (`sync_job.py`):** O job diário de sincronização analisa e extrai o ano da data de pagamento de cada provento mapeado. Caso o ano de pagamento ultrapasse o limite de segurança (`> now.year + 1`), o registro é descartado antes da persistência, garantindo alinhamento estrito com as restrições da camada de banco de dados.

### 7.5. Outros Módulos e Subsistemas
*   **Visualização e Análise de Proventos e Derivativos:** Tabelas HTML customizadas, modais de adição com botões explícitos de salvamento e cancelamento (`views/proventos_historico.py`) e diálogos interativos para consultas comparativas, resumos anuais/por classe e o scanner avançado de estratégias de opções (`opcoes_net_service.py` e `derivativos_futuros.py`), cobrindo simultaneamente Cash-Secured PUTs e Lançamento Coberto de CALLs com validação de lote mínimo e trava opcional de Preço Médio, complementado pelo sistema de enriquecimento intraday de cotações da B3.
*   **Relatório Executivo e Crescimento Patrimonial:** Relatórios preditivos em PDF gerados com ReportLab e IA, acompanhados de rastreamento de pico histórico e saldo diário.
*   **Mapeamento e Classificação de Ativos:** Tratamento unificado de tipos de ativos, incluindo suporte dedicado a ETFs de criptomoedas (`CRYPTO_ETFS`) e regras de rebalanceamento via "Radar de Balanceamento".
