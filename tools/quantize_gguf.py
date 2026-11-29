# SPDX-License-Identifier: Apache-2.0
import ctypes, sys, llama_cpp
src, dst = sys.argv[1], sys.argv[2]
ftype = getattr(llama_cpp, sys.argv[3] if len(sys.argv) > 3 else "LLAMA_FTYPE_MOSTLY_Q4_K_M")
params = llama_cpp.llama_model_quantize_default_params()
params.ftype = ftype
print("quantizing", src, "->", dst, "ftype", ftype, flush=True)
rc = llama_cpp.llama_model_quantize(src.encode(), dst.encode(), ctypes.byref(params))
print("rc", rc, flush=True)
raise SystemExit(rc)
