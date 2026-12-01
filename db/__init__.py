# Fachada para o pacote db - Facilita a transição e mantém compatibilidade
from db.connection import (
    get_db_connection,
    init_connection_pool,
    init_db,
    get_database_url
)

from db.auth import (
    verify_user,
    create_user,
    get_user_count,
    hash_password,
    verify_password,
    get_user_by_email,
    get_all_users,
    admin_create_user,
    admin_update_user,
    admin_unlock_user,
    admin_delete_user,
    get_user_details,
    update_user_theme,
    update_user_profile,
    update_user_password,
    trigger_unblock_thread,
    create_password_reset_token,
    verify_password_reset_token,
    reset_password_with_token
)

from db.assets import (
    get_all_assets,
    add_empty_asset,
    get_asset_by_id,
    add_asset_operation,
    update_asset_operation,
    delete_asset_operation,
    delete_asset,
    get_asset_history,
    get_all_asset_histories,
    add_or_update_fixed_income_asset,
    update_asset_valuation,
    get_user_allocations,
    save_user_allocations,
    recalculate_asset_balance,
    infer_asset_type,
    update_asset,
    import_assets_csv,
    CRYPTO_ETFS
)

from db.dividends import (
    get_proventos,
    save_provento,
    delete_proventos_ativo_ano,
    get_proventos_provisionados_calculados,
    clear_proventos_provisionados,
    clear_all_proventos_provisionados,
    add_provento_provisionado,
    import_proventos_csv,
    get_total_proventos_by_ticker,
    get_total_proventos_all_tickers,
    check_and_create_next_year_dashboard,
    get_all_total_proventos,
    upsert_provento_provisionado,
    sync_proventos_from_provisionados
)

from db.options import (
    get_opcoes,
    insert_opcao,
    update_opcao,
    delete_opcao,
    get_opcoes_import,
    get_all_open_opcoes,
    update_opcao_strike
)

from db.utils import (
    save_sync_log,
    get_last_sync_log,
    check_sync_today,
    check_sync_completed_today,
    log_sync_execution
)

from db.crescimento import (
    get_crescimento_patrimonial,
    save_crescimento_patrimonial,
    update_crescimento_patrimonial,
    delete_crescimento_patrimonial,
    get_crescimento_record_by_year,
    sync_crescimento_patrimonial_current_year,
    check_and_rollover_crescimento_all_users,
    record_daily_balance,
    get_pico_historico
)

from db.ativos_precos import (
    import_ativos_precos_csv,
    upsert_ativos_precos_batch,
    get_all_ativos_precos,
    delete_all_ativos_precos,
    update_user_assets_from_ativos_precos,
    update_ativo_preco
)

