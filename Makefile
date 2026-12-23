.PHONY: help test lint dataset manifest train smoke-train onnxrt tflite tensorrt neutron bench-cpu clean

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

clean:
	rm -rf .pytest_cache __pycache__ */__pycache__ */*/__pycache__
	rm -rf $(BUNDLE)
	rm -rf benchmarks/results
