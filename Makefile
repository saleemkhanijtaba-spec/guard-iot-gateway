.PHONY: tables timing verify crash firmware live policy build
build:
	bash host/build.sh && bash fw/build_bench.sh
tables:
	python3 code/make_tables.py && python3 code/make_embedded_tables.py
timing: build
	python3 py/equiv.py && python3 py/emb_exp.py && python3 py/dse.py && python3 py/ops_n.py && python3 py/wcet_all.py && python3 py/wcet_renew.py && python3 py/renew_c.py && python3 py/config_tool.py && python3 py/test_crypto.py
verify:
	python3 verify/prove.py && gcc -O2 -fsanitize=undefined -fno-sanitize-recover=all -o verify/exhaust verify/exhaust.c fw/guard.c && ./verify/exhaust | tee results/exhaust.txt && bash verify/cbmc.sh && bash verify/renew.sh
crash:
	gcc -O2 -w host/ties.c fw/guard.c -o build/ties && ./build/ties
	bash host/crash_all.sh > results/crash.txt 2>&1 && bash host/crash_rand.sh > results/crash_rand.txt 2>&1 && bash host/crash_count.sh > results/redundant.txt && bash host/crash_renew.sh > results/crash_renew.txt
firmware:
	python3 py/fw_faults.py && python3 py/fw_rand.py && python3 py/fw_scen.py && python3 py/restart_margin.py && python3 py/rta_check.py && python3 py/adv_prio.py
live:
	bash code/testbed.sh $(BESU_HOME) $(PWD)/build/net $$(python3 py/gateway_address.py) && sleep 60 && python3 py/live.py plain && python3 py/live.py cut && python3 py/live.py validator $(PWD)/build/net
policy:
	python3 code/exp_all.py && python3 code/exp_extra.py && python3 code/attack.py && python3 code/uplink.py && python3 code/endtoend.py && python3 code/guards.py && python3 code/renewal.py && python3 code/test_guard.py
