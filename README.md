---

# Agente de Auto Deploy e Orquestrador de CI/CD (Multi-Agente)

Este projeto apresenta um sistema avançado de Continuous Integration/Continuous Deployment (CI/CD) orquestrado por um agente principal, `auto_push.py`. Utilizando inteligência artificial (Gemini API) e uma arquitetura multi-agente, ele automatiza o processo de versionamento semântico, geração de mensagens de commit, execução de testes e atualização de documentação antes de realizar o commit e o push das alterações para o repositório.

## Funcionalidades Principais

*   **Orquestração de Pipeline Multi-Agente:** O `auto_push.py` atua como um orquestrador, coordenando a execução de outros agentes especializados (como um Agente de Testes e um Agente de Documentação) para garantir a qualidade e a atualização do projeto em cada deploy.
*   **Versionamento Semântico Automatizado (SemVer):**
    *   Utiliza a IA (Gemini) para analisar o `git diff` e determinar de forma inteligente o tipo de incremento de versão (major, minor ou patch) conforme as boas práticas do Versionamento Semântico.
    *   Cria e gerencia o arquivo `.version` automaticamente, iniciando em `1.0.0` se não existir.
*   **Geração de Mensagens de Commit por IA:** A inteligência artificial é empregada para gerar mensagens de commit concisas, claras e padronizadas, que incluem a nova versão do projeto.
*   **Integração com Agente de Testes:** Antes de qualquer commit, o orquestrador invoca um `test_agent.py` para executar os testes do projeto. Se os testes falharem, o processamento de deploy é abortado, garantindo a integridade do código. A cobertura de testes foi expandida para incluir verificações robustas nas funcionalidades de autenticação, cenários de login por nome de usuário e e-mail, tratamento case-insensitive e de espaços em branco, testes de interface de usuário (UI) para aplicações Streamlit (incluindo testes de robustez e fallback do componente v2 de tabelas clicáveis, rolagem vertical com alturas dinâmicas e posicionamento fixo/sticky para cabeçalhos e rodapés, além de testes automatizados para o diálogo de adição de ativos em Proventos Históricos com validação do botão de cancelar), testes de cobertura para o módulo de derivativos futuros (suportando estratégias de PUT e CALL com mapeamento de séries mensais da B3 A-L/M-X, seleção baseada na quantidade em carteira em múltiplos de 100, trava opcional de preço médio, inversão Black-Scholes para Delta de CALL e PUT, enriquecimento intraday B3 em lote e renderização em tabelas HTML modernas), funções de formatação, crescimento percentual (YoY), tabelas consolidadas em HTML otimizado, visualizações aprimoradas de **Proventos Provisionados** (com validação temporal estrita que limita a sincronização automática no máximo ao ano posterior ao corrente `now.year + 1`, liberada apenas a partir de 1º de dezembro) e **Histórico Mensal** com badges de crescimento e valores médios, e o novo módulo de **Ranking de Pagadores** (tabelas HTML com badges de pódio e gráficos de barras horizontais Plotly). O `test_agent.py` gera um relatório detalhado em formato HTML, que é automaticamente aberto ao final do pipeline.
*   **Integração com Agente de Documentação:** Após os testes, um `doc_agent.py` é executado para criar ou atualizar automaticamente a documentação do projeto, utilizando **diretrizes de contexto específicas** para cada tipo de documento (`README.md`, `docs/architecture.md`, `docs/manual_do_usuario.md`).
*   **Geração de Relatórios Executivos Inteligentes por IA:** Um módulo `Report Executivo` utiliza a IA (Gemini API) para realizar uma análise macroeconômica personalizada do portfólio do investidor, inferindo perfil de risco, detectando objetivos patrimoniais, ativos sob pressão/desconto, aportes líquidos no ano corrente, proventos mensais e suporte a múltiplas moedas (e.g., USD), consolidando a análise na aba dedicada de **Crescimento Patrimonial** e gerando um PDF profissional.
*   **Análise Aprofundada de Performance do Portfólio:** A interface da "Visão Geral" do portfólio inclui a aba **"Performance de Ativos"**, oferecendo métricas consolidadas como "Valor Investido", "Valor Atual", "Total Proventos", "Retorno Total", "Perc. de Retorno", "Yield On Cost (YOC)" e "Dividend Yield (DY)".
*   **Rolagem Vertical Inteligente e Layouts HTML Aprimorados ("Meus Ativos", "Performance de Ativos" e "Radar de Ativos"):** Tabelas HTML interativas estruturadas para eliminar scroll lateral, incorporando rolagem vertical dinâmica (padrão de 10 registros para visões gerais/performance e 6 registros para o Radar Brasil) com cabeçalhos e rodapés de totais consolidados fixos (`position: sticky`), preservando a usabilidade e a estética moderna do painel.
*   **Crescimento Percentual Ano a Ano (YoY) e Tabelas HTML Modernizadas (Proventos Provisionados e Histórico Mensal):** Módulos de visualización de proventos (BRL e USD) enriquecidos com colunas dedicadas, utilitários de cálculo de YoY (`compute_yoy_growth_pct` e `format_growth_pct`) e renderizados por meio de tabelas HTML modernas e compactas (`build_proventos_provisionados_table_html`, `build_historico_mensal_table_html` e `build_consolidado_anual_table_html`). Destacam visualmente variações positivas (verde) e negativas (vermelho), ativos vendidos no ano corrente, mês recorde ou corrente (laranja), linhas de total, badges de crescimento YoY, valor médio acumulado e alinhamento estrito às diretrizes de privacidade de dados (`hide_values`), estruturados em HTML otimizado sem quebras em blocos Markdown (`st.markdown` com `unsafe_allow_html=True`).
*   **Diálogo de Adição de Ativo em Proventos Históricos Aprimorado:** Seção interativa de inclusão de ativos no histórico mensal equipada com colunas dedicadas para ações (`✅ Adicionar` e `Cancelar`), tratamento de sufixos de mercado (`.SA` automático), limpeza de estados de edição e reexecução fluida da interface (`st.rerun`).
*   **Ranking de Pagadores Aprimorado:** Seção dedicada aos ativos que mais geraram renda passiva estruturada em layout lado a lado com tabela HTML moderna e compacta (`build_ranking_pagadores_table_html`), badges de pódio estilizados para os três primeiros lugares (`🥇 #1`, `🥈 #2`, `🥉 #3`), cálculo automático de participação percentual, totalizador e um gráfico de barras horizontal Plotly otimizado (`build_ranking_pagadores_chart`) com líder destacado em verde e rótulos sem sobreposição.
*   **Gestão Automatizada do Crescimento Patrimonial:** Rastreamento do **Pico Histórico**, virada e registro automático de saldo diário através de jobs de sincronização (`sync_job.py`) e interações na interface Streamlit.
*   **Scanner Avançado de Derivativos e Futuros (Cash-Secured PUTs e Lançamento Coberto de CALLs):** 
    *   Implementação do módulo especializado `opcoes_net_service.py`, que realiza consulta automatizada de cadeias de opções (PUT e CALL) com suporte a sessões autenticadas no portal `opcoes.net.br` e fallback inteligente via modelo Black-Scholes para estimativa de Delta e Volatilidade Implícita (incluindo inversão por bisseção para Delta positivo de CALLs).
    *   **Enriquecimento Intraday B3 em Lote:** O serviço realiza varredura com multithreading (`ThreadPoolExecutor`) e cotação oficial intraday (~15 min de atraso) diretamente na API pública da B3 (`cotacao.b3.com.br`) para os contratos candidatos. Isso atualiza o spot das ações, valida negócios do dia e recalcula dinamicamente o Delta via Black-Scholes utilizando o prêmio e o preço atual do pregão.
    *   Aba **"Derivativos Futuros"** integrada ao painel de derivativos (inicialmente restrita ao usuário ID 1), oferecendo um scanner automatizado com alternância instantânea entre estratégias de **PUT** (venda coberta em dinheiro) e **CALL** (lançamento coberto com posição da carteira em lotes de 100 arredondados para baixo e trava opcional de preço médio $\ge$ PM). Permite simulações instantâneas de alocação de capital, filtragem por delta máximo, liquidez (negócios), vencimentos mensais padrão da B3 baseados no calendário financeiro oficial (`holidays.financial_holidays`), seleção da melhor opção OTM, indicação clara da fonte de cotação (B3 Intraday vs. Fechamento) e cálculo automático de prêmio estimado e retorno percentual.
*   **Sincronização Segura de Proventos e Limitação Temporal:** Lógica aprimorada de sincronização de proventos a partir de provisionados (`sync_proventos_from_provisionados` e `get_max_sync_proventos_year`), implementando regra restritiva temporal: de janeiro a novembro, permite sincronização apenas até o ano corrente (`now.year`); a partir de 1º de dezembro, permite a sincronização no máximo até o ano posterior ao corrente (`now.year + 1`), evitando a criação indevida de registros múltiplos anos à frente.
*   **Componentes Customizados e Resiliência em UI (Streamlit Components v2):** Integração do componente customizado `cv_clickable_html_table` (`components/clickable_table.py`) com carregamento lazy resiliente (`_get_clickable_table_renderer`) vinculado ao runtime ativo do Streamlit e fallback automático para `st.markdown` em caso de indisponibilidade ou reinicialização de instâncias (como no Streamlit Cloud).
*   **Compatibilidade Aprimorada:** Configurações atualizadas para os padrões recentes do Streamlit (`st.image(..., width="stretch")`), tratamento robusto de exceções de rede/APIs e forçamento de codificação UTF-8 no console.
*   **Processo de Deploy Robusto:** Automatiza `git add`, `git commit` e `git push` com relatórios HTML de testes abertos automaticamente no navegador.
*   **Radar de Balanceamento e Aporte Inteligente:** Identifica o "Melhor Ativo para Aporte" com base em metas de alocação, preços de teto e priorização global entre mercados (Brasil e EUA).
*   **Gestão de Ativos e Preços de Referência (Admin):** Importação automática de preços via web scraping da plataforma VG Research (`vg_research_service.py`) abrangendo múltiplas páginas, upsert na tabela `ativos_precos`, cálculo automático de Preço Justo (`Preço Teto * 1.20`), edição interativa com símbolos monetários corretos (R$ ou US$) e rotina mensal automática com alerta por e-mail em caso de falha.

## Pré-requisitos

Para executar este projeto, você precisará ter instalado:

*   **Python 3.x:** Recomendado Python 3.8 ou superior.
*   **pip:** Gerenciador de pacotes do Python.
*   **Git:** Sistema de controle de versão.
*   **Chave de API do Google AI Studio (Gemini API):** Para a funcionalidade de IA.
*   **Pytest:** Usado pelo Agente de Testes (versão 8.0.0 ou superior).
*   **Streamlit:** Framework para criação de aplicações web interativas.
*   **PostgreSQL & psycopg2:** Banco de dados relacional e driver Python.
*   **reportlab & matplotlib:** Bibliotecas para geração de relatórios PDF e gráficos.
*   <b>google-generativeai, pandas, curl-cffi, beautifulsoup4, holidays, requests:</b> Bibliotecas para IA, manipulação de dados, requisições HTTP, web scraping e calendário financeiro/feriados da B3.

## Instalação

Siga os passos abaixo para configurar o ambiente e começar a usar o agente:

1.  **Clone o repositório:**
    ```bash
    git clone <URL_DO_SEU_REPOSITORIO>
    cd <nome_do_seu_repositorio>
    ```

2.  **Crie e ative um ambiente virtual:**
    ```bash
    python -m venv venv
    # No Windows:
    venv\Scripts\activate
    # No macOS/Linux:
    source venv/bin/activate
    ```

3.  **Instale as dependências:**
    ```bash
    pip install -r requirements.txt
    ```

4.  **Configure suas chaves de API e variáveis de ambiente:**
    Crie um arquivo chamado `.env` na raiz do projeto e adicione as configurações necessárias:
    ```
    GEMINI_API_KEY=SUA_CHAVE_DE_API_DO_GEMINI_AQUI
    ADMIN_EMAIL=SEU_EMAIL_PARA_NOTIFICACOES_AQUI

    # Credenciais para o serviço de pesquisa VG Research (web scraping)
    VG_RESEARCH_EMAIL=SEU_EMAIL_VG_RESEARCH_AQUI
    VG_RESEARCH_PASSWORD=SEU_SENHA_VG_RESEARCH_AQUI

    # Credenciais opcionais para o scanner de opções (opcoes.net.br)
    OPCOES_NET_CPF=SUA_CPF_AQUI
    OPCOES_NET_PASSWORD=SEU_SENHA_OPCOES_NET_AQUI

    # Configurações de SMTP para envio de alertas e e-mails do sistema
    SMTP_EMAIL=SUA_EMAIL_SMTP_AQUI
    SMTP_PASSWORD=SUA_SENHA_SMTP_AQUI
    ```
    *Dica: Credenciais também podem ser fornecidas via `st.secrets` no Streamlit Cloud.*

5.  **Inicialização do Banco de Dados (PostgreSQL):**
    Configure seu servidor PostgreSQL. O projeto adota um padrão de conexão direta por operação (`get_db_connection` como context manager que abre e fecha conexões imediatamente) para compatibilidade com o recurso **"Auto-Suspend" de provedores como a Neon.tech**. A função `init_db()` cria as tabelas do sistema (incluindo `users`, `ativos_precos`, `historico_saldo_diario`, etc.) e executa migrações de esquema e tratamento de registros legados.

## Uso

Para utilizar o Agente de Auto Deploy, siga este fluxo de trabalho:

1.  **Faça suas alterações no código.**
2.  **Execute o script principal:**
    ```bash
    python auto_push.py
    ```

O `auto_push.py` irá:
*   Verificar alterações em staging.
*   Executar o `test_agent.py` (interrompendo o processo em caso de falhas).
*   Executar o `doc_agent.py` para atualizar a documentação.
*   Calcular o versionamento semântico via IA, atualizar `.version` e gerar mensagens de commit padronizadas.
*   Realizar `git commit` e `git push` para o branch padrão.
*   Abrir o relatório HTML de testes (`docs/test_report.html`) no navegador.

**Para acessar funcionalidades avançadas na interface Streamlit:**
*   Acesse o **Report Executivo** pelo menu de perfil para gerar análises e PDFs, acompanhando a aba de **Crescimento Patrimonial**.
*   Acesse o painel de **Derivativos** para utilizar a aba **Derivativos Futuros** (Scanner avançado de PUTs e CALLs com enriquecimento intraday B3, validação de lotes mínimos de 100 ações e trava de preço médio).
*   Acesse a seção de **Proventos > Histórico e Provisionados** para analisar o desempenho de renda passiva com tabelas HTML modernas (`build_proventos_provisionados_table_html`, `build_historico_mensal_table_html`), diálogos de inclusão estruturados com botões de confirmação e cancelamento, e gráficos interativos.

## Arquitetura do Projeto

*   `auto_push.py`: Orquestrador principal do pipeline de CI/CD.
*   `opcoes_net_service.py`: Serviço dedicado à integração com o portal `opcoes.net.br` e cotações intraday da B3 (`cotacao.b3.com.br`), gerencimento de séries mensais oficiais da B3 (CALLs A-L e PUTs M-X), autenticação via `curl_cffi`, requisições paralelas em lote (`ThreadPoolExecutor`), cálculo de vencimentos mensais considerando feriados financeiros oficiais, parsing de cotações, tratamento de gregas e inversões Black-Scholes (para PUT e CALL) como fallback.
*   `vg_research_service.py`: Serviço de web scraping para extração de preços de referência da VG Research.
*   `sync_job.py`: Script de sincronização agendada para rotinas de manutenção, virada anual, saldo diário, sincronização controlada de proventos provisionados (limitada temporalmente ao ano posterior no mês de dezembro) e atualização mensal de preços de ativos.
*   `app.py`: Ponto de entrada da aplicação Streamlit e gerenciamento de sessões.
*   `components/clickable_table.py`: Componente customizado Streamlit v2 para tabelas HTML com suporte nativo a cliques em linhas (`tr[data-row-id]`) e mecanismo de registro lazy/fallback.
*   `services.py`: Funções utilitárias de cotações de mercado (Yahoo Finance, Banco Central, lotes de indicadores).
*   `services/executive_report_service.py`: Lógica de consolidação de portfólio, análise de IA e geração de relatórios em PDF.
*   `db/`: Módulos de persistência (`connection.py`, `auth.py`, `assets.py`, `crescimento.py`, `dividends.py` — incluindo regras de validação como `get_max_sync_proventos_year`, `options.py`, `ativos_precos.py`).
*   `views/`: Controladores de interface Streamlit, incluindo `auth.py`, `derivativos.py`, `derivativos_futuros.py` (renderização otimizada via `build_derivativos_futuros_table_html` com suporte a PUT e CALL), `geral.py` (renderização otimizada com rolagem vertical dinâmica e sticky headers/footers para `build_meus_ativos_table_html` e `build_performance_ativos_table_html`), `proventos.py`, `proventos_resumo.py`, `proventos_futuro.py`, `proventos_historico.py` (incluindo diálogos de inclusão de ativos com botões de Ação e Cancelamento), `proventos_ranking.py`, `report_executivo.py`, `admin_import_precos.py`, entre outros.
*   `utils/`: Funções utilitárias e formatadores (`formatters.py`, incluindo cálculo YoY `compute_yoy_growth_pct` e formatação `format_growth_pct`).
*   `docs/`: Documentação técnica (`architecture.md`, `manual_do_usuario.md`, relatórios PDF de exemplo e relatório de testes `test_report.html`).
*   `tests/`: Suíte automatizada com 70+ testes unitários e de integração (incluindo `test_dividends_rollover.py` cobrindo `test_get_max_sync_proventos_year`, regras de bloqueio temporal de proventos, e testes de interface para o diálogo de adição em proventos históricos com verificação de botões de salvamento e cancelamento, além de `test_opcoes_net_service.py` e `test_formatters.py`) cobrindo mapeamento de séries de CALL/PUT da B3, seleção de opções com base em quantidade em carteira (múltiplo de 100), trava de preço médio, inversão Black-Scholes para CALL, rolagem vertical em tabelas HTML, sticky headers/footers, componentes customizados de UI, lazy registration, enriquecimento intraday B3, autenticação, formatação YoY, tabelas HTML consolidadas anuais, proventos provisionados, histórico mensal, ranking de pagadores, gráficos Plotly, preços e web scraping.

## Contribuição

Contribuições são bem-vindas! Abra uma issue ou envie um pull request para melhorias, novas funcionalidades ou correções de bugs.

## Licença

Este projeto está licenciado sob a licença MIT. Veja o arquivo `LICENSE` para mais detalhes.
