.PHONY: help test lint dataset manifest train smoke-train onnxrt tflite tensorrt neutron bench-cpu clean fixture-bundle verify-bundle smoke-verdin-cpu smoke-jetson integration-sim report chaos-list e2e-host

PY ?= python3
BUNDLE ?= models/parking/bundle
PKLOT_ROOT ?= datasets/pklot

help:
	@echo "Targets:"
	@echo "  test          - run unit tests (pytest tests/unit)"
	@echo "  dataset       - fetch PKLot (requires network)"
	@echo "  manifest      - build train/val/test manifest from cached PKLot"
	@echo "  smoke-train   - 1-epoch tiny training run for pipeline validation"
	@echo "  train         - full training run (uses GPU if available)"
	@echo "  onnxrt        - validate ONNX export + emit golden corpus"
	@echo "  tflite        - validate TFLite INT8 + emit golden corpus"
	@echo "  tensorrt JETSON=<ssh-alias>  - build TRT engine on Jetson"
	@echo "  neutron       - run NXP eIQ neutron-converter (requires SDK under tools/eiq-neutron-sdk/)"
	@echo "  bench-cpu     - host CPU TFLite baseline benchmark"
	@echo "  lab-test      - run arch/unpacked/edge-lab/ ./lab test (host-local sim)"
	@echo "  fixture-bundle - build a TEST_ONLY synthetic bundle (no PKLot needed)"
	@echo "  verify-bundle  - validate model_contract.json against the actual artifacts"

test:
	pytest tests/unit -v

lab-test:
	cd arch/unpacked/edge-lab && ./lab test

dataset:
	$(PY) training/pklot.py fetch --root $(PKLOT_ROOT)

manifest:
	$(PY) training/pklot.py manifest --root $(PKLOT_ROOT) --out $(PKLOT_ROOT)/splits

smoke-train:
	$(PY) training/train_export.py --smoke --pklot-root $(PKLOT_ROOT) --splits $(PKLOT_ROOT)/splits --bundle $(BUNDLE)

train:
	$(PY) training/train_export.py --pklot-root $(PKLOT_ROOT) --splits $(PKLOT_ROOT)/splits --bundle $(BUNDLE)

onnxrt:
	$(PY) conversion/convert.py --bundle $(BUNDLE) onnxrt

tflite:
	$(PY) conversion/convert.py --bundle $(BUNDLE) tflite

tensorrt:
	$(PY) conversion/convert.py --bundle $(BUNDLE) tensorrt --host $(JETSON)

neutron:
	$(PY) conversion/convert.py --bundle $(BUNDLE) neutron

bench-cpu:
	$(PY) benchmarks/harness.py --bundle $(BUNDLE) --dut host-cpu --backend tflite-cpu --warmup 50 --measured 1000

fixture-bundle:
	$(PY) tools/make_fixture_bundle.py --bundle $(BUNDLE) --n-per-class 128 --epochs 1

verify-bundle:
	$(PY) tools/verify_bundle.py --bundle $(BUNDLE)

# Hardware smoke tests — expect the target machine to already have the
# bundle copied to the given path.
smoke-verdin-cpu:
	$(PY) deployment/imx95/smoke.py --tflite $(BUNDLE)/net.tflite --warmup 20 --measured 200

smoke-jetson:
	$(PY) deployment/jetson/smoke.py --plan $(BUNDLE)/net.plan --warmup 20 --measured 200

# M2.5 scene-sweep integration (assumes `./lab up sim` is already running)
integration-sim:
	$(PY) tests/integration/scene_sweep.py --scenes 20 --deadline 180

report:
	$(PY) benchmarks/report.py

chaos-list:
	$(PY) tests/reliability/chaos.py list

# One-shot host-side end-to-end: fixture bundle → conversion validators
# → host-cpu benchmark → report aggregation. Proves the whole M3/M4/M6
# chain in a reproducible way on any machine with the .venv set up,
# without needing PKLot, the NXP SDK, or either DUT. Takes ~2 min on
# a modern CPU.
e2e-host: fixture-bundle verify-bundle onnxrt tflite bench-cpu report
	@echo
	@echo "=== End-to-end host chain complete ==="
	@echo "    contract: $(BUNDLE)/model_contract.json"
	@echo "    goldens:  $(BUNDLE)/golden.*.json"
	@echo "    bench:    benchmarks/results/"
	@echo "    report:   benchmarks/report/latest.md"
	@echo "    dashboard assets: dashboard/assets/bench.js"

clean:
	rm -rf .pytest_cache __pycache__ */__pycache__ */*/__pycache__
	rm -rf $(BUNDLE)
	rm -rf benchmarks/results
