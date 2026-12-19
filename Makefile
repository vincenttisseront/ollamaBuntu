.PHONY: lint i18n i18n-check test test-ui bundle captures

lint:
	# SC2319 exclu : les tests écrivent « [ condition ]; ok $$? » à dessein (le code de retour de la condition)
	shellcheck -S warning -e SC2034,SC2154,SC2319 build.sh lib/*.sh src/installer/*.sh src/rootfs/usr/local/sbin/ollamabuntu-update src/rootfs/usr/local/lib/ollamabuntu/rollback.sh tests/unit/*.sh

I18N = python3 tools/i18n/build_catalog.py

i18n:
	$(I18N)

i18n-check:
	$(I18N) --check

test:
	PYTHONDONTWRITEBYTECODE=1 python3 tests/unit/router_balance_test.py
	PYTHONDONTWRITEBYTECODE=1 python3 tests/unit/router_failover_test.py
	PYTHONDONTWRITEBYTECODE=1 python3 tests/unit/queue_test.py
	PYTHONDONTWRITEBYTECODE=1 python3 tests/unit/prio_critical_test.py
	PYTHONDONTWRITEBYTECODE=1 python3 tests/unit/flex_balance_test.py
	PYTHONDONTWRITEBYTECODE=1 python3 tests/unit/balancing_test.py
	PYTHONDONTWRITEBYTECODE=1 python3 tests/unit/balance_queue_test.py
	PYTHONDONTWRITEBYTECODE=1 python3 tests/unit/balance_swap_test.py
	PYTHONDONTWRITEBYTECODE=1 python3 tests/unit/gpu_discovery_blocks_test.py
	PYTHONDONTWRITEBYTECODE=1 python3 tests/unit/gpu_journal_flood_test.py
	PYTHONDONTWRITEBYTECODE=1 python3 tests/unit/fleet_origin_test.py
	PYTHONDONTWRITEBYTECODE=1 python3 tests/unit/costs_test.py
	PYTHONDONTWRITEBYTECODE=1 python3 tests/unit/sso_test.py
	PYTHONDONTWRITEBYTECODE=1 python3 tests/unit/privacy_test.py
	PYTHONDONTWRITEBYTECODE=1 python3 tests/unit/privacy_admin_test.py
	PYTHONDONTWRITEBYTECODE=1 python3 tests/unit/rag_test.py
	PYTHONDONTWRITEBYTECODE=1 python3 tests/unit/rag_router_test.py
	PYTHONDONTWRITEBYTECODE=1 python3 tests/unit/rag_admin_test.py
	PYTHONDONTWRITEBYTECODE=1 python3 tests/unit/gpu_journal_test.py
	PYTHONDONTWRITEBYTECODE=1 python3 -I tests/unit/csp_inline_test.py
	PYTHONDONTWRITEBYTECODE=1 python3 tests/unit/power_test.py
	PYTHONDONTWRITEBYTECODE=1 python3 tests/unit/power_admin_test.py
	PYTHONDONTWRITEBYTECODE=1 python3 tests/unit/power_router_test.py
	PYTHONDONTWRITEBYTECODE=1 python3 tests/unit/fit_test.py
	PYTHONDONTWRITEBYTECODE=1 python3 tests/unit/llamacpp_test.py
	PYTHONDONTWRITEBYTECODE=1 python3 tests/unit/llama_engine_test.py
	PYTHONDONTWRITEBYTECODE=1 python3 tests/unit/llama_admin_test.py
	PYTHONDONTWRITEBYTECODE=1 python3 tests/unit/strata_test.py
	PYTHONDONTWRITEBYTECODE=1 python3 tests/unit/strata_engine_test.py
	PYTHONDONTWRITEBYTECODE=1 python3 tests/unit/strata_admin_test.py
	PYTHONDONTWRITEBYTECODE=1 python3 -I tests/unit/redirect_router_test.py
	PYTHONDONTWRITEBYTECODE=1 python3 -I tests/unit/redirect_admin_test.py
	PYTHONDONTWRITEBYTECODE=1 python3 -I tests/unit/rcache_test.py
	PYTHONDONTWRITEBYTECODE=1 python3 -I tests/unit/agentguard_test.py
	PYTHONDONTWRITEBYTECODE=1 python3 -I tests/unit/ram_test.py
	PYTHONDONTWRITEBYTECODE=1 python3 -I tests/unit/perf2_test.py
	PYTHONDONTWRITEBYTECODE=1 python3 -I tests/unit/accel_admin_test.py
	PYTHONDONTWRITEBYTECODE=1 python3 -I tests/unit/rag_fast_test.py
	PYTHONDONTWRITEBYTECODE=1 python3 -I tests/unit/optimize_test.py
	PYTHONDONTWRITEBYTECODE=1 python3 -I tests/unit/switch_test.py
	PYTHONDONTWRITEBYTECODE=1 python3 tests/unit/gpu_auto_test.py
	bash tests/unit/crypt_engine_test.sh
	PYTHONDONTWRITEBYTECODE=1 python3 tests/unit/online_update_test.py
	PYTHONDONTWRITEBYTECODE=1 python3 tests/unit/hf_test.py
	PYTHONDONTWRITEBYTECODE=1 python3 tests/unit/limits_test.py
	PYTHONDONTWRITEBYTECODE=1 python3 tests/unit/monitor_test.py
	PYTHONDONTWRITEBYTECODE=1 python3 tests/unit/admin_features_test.py
	PYTHONDONTWRITEBYTECODE=1 python3 tests/unit/backup_test.py
	PYTHONDONTWRITEBYTECODE=1 python3 tests/unit/evals_test.py
	PYTHONDONTWRITEBYTECODE=1 python3 tests/unit/modelupdate_test.py
	bash tests/unit/rollback_test.sh
	bash tests/unit/host_docker_test.sh
	PYTHONDONTWRITEBYTECODE=1 python3 tests/unit/router_limits_test.py
	PYTHONDONTWRITEBYTECODE=1 python3 tests/unit/router_expiry_test.py
	PYTHONDONTWRITEBYTECODE=1 python3 tests/unit/batch2_test.py
	bash tests/unit/gpu_ready_test.sh
	PYTHONDONTWRITEBYTECODE=1 python3 tests/unit/gpu_guard_test.py
	PYTHONDONTWRITEBYTECODE=1 python3 tests/unit/perf_test.py
	PYTHONDONTWRITEBYTECODE=1 python3 tests/unit/router_batch3_test.py
	PYTHONDONTWRITEBYTECODE=1 python3 tests/unit/ops3_test.py
	PYTHONDONTWRITEBYTECODE=1 python3 tests/unit/catalog_sources_test.py
	PYTHONDONTWRITEBYTECODE=1 python3 tests/unit/webui_url_test.py
	PYTHONDONTWRITEBYTECODE=1 python3 tests/unit/queue_chart_test.py
	PYTHONDONTWRITEBYTECODE=1 python3 tests/unit/webui_pwd_test.py
	PYTHONDONTWRITEBYTECODE=1 python3 tests/unit/webui_sso_test.py
	PYTHONDONTWRITEBYTECODE=1 python3 tests/unit/webui_searx_test.py
	PYTHONDONTWRITEBYTECODE=1 python3 tests/unit/webui_terminal_test.py
	PYTHONDONTWRITEBYTECODE=1 python3 tests/unit/webui_plugins_test.py

# Console web (jsdom requis : npm install --no-save jsdom@24)
test-ui:
	node tests/unit/online_update_ui_test.js
	node tests/unit/ops_ui_test.js
	node tests/unit/batch2_ui_test.js
	node tests/unit/batch3_ui_test.js
	node tests/unit/webui_pwd_ui_test.js
	node tests/unit/modelmap_ui_test.js
	node tests/unit/lab_ui_test.js
	node tests/unit/modelupdate_ui_test.js
	node tests/unit/queue_ui_test.js
	node tests/unit/costs_ui_test.js
	node tests/unit/sso_ui_test.js
	node tests/unit/privacy_ui_test.js
	node tests/unit/rag_ui_test.js
	node tests/unit/power_ui_test.js
	node tests/unit/redirect_ui_test.js
	node tests/unit/accel_ui_test.js
	node tests/unit/fit_ui_test.js
	node tests/unit/webui_plugins_ui_test.js
	node tests/unit/webui_terminal_ui_test.js
	node tests/unit/optimize_ui_test.js
	node tests/unit/switch_ui_test.js

# Captures de la console (Playwright requis ; définir OB_BANC_PASSWORD, lancer d'abord : python3 tools/visuel/banc.py 8765)
captures:
	mkdir -p captures-console
	node tools/visuel/captures.js 8765 captures-console

# Archive de mise à jour en ligne (OB_VERSION=AAAA.MM.JJ-HHMM, OB_SIGNING_KEY=clé privée pour signer)
bundle:
	./build.sh --bundle
