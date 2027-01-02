// Optional OpenCL 1.2 backend. No SDK or vendor library is required to link.
// Only CL_DEVICE_TYPE_GPU is eligible. A missing device is observable from LP.
#include "locks.h"
#include <stdlib.h>
#include "budget.h"
#include <string.h>
#ifndef _WIN32
#include <dlfcn.h>
#endif

typedef void *Handle;
typedef uint32_t U;
typedef uint64_t Bits;
typedef int32_t Status;
typedef struct {
  Status (*GetPlatformIDs)(U, Handle *, U *);
  Status (*GetDeviceIDs)(Handle, Bits, U, Handle *, U *);
  Handle (*CreateContext)(const intptr_t *, U, const Handle *, void (*)(const char *,const void *,size_t,void *), void *, Status *);
  Handle (*CreateCommandQueue)(Handle, Handle, Bits, Status *);
  Handle (*CreateProgramWithSource)(Handle, U, const char **, const size_t *, Status *);
  Status (*BuildProgram)(Handle, U, const Handle *, const char *, void (*)(Handle,void *), void *);
  Handle (*CreateKernel)(Handle, const char *, Status *);
  Handle (*CreateBuffer)(Handle, Bits, size_t, void *, Status *);
  Status (*SetKernelArg)(Handle, U, size_t, const void *);
  Status (*EnqueueNDRangeKernel)(Handle, Handle, U, const size_t *, const size_t *, const size_t *, U, const Handle *, Handle *);
  Status (*EnqueueReadBuffer)(Handle, Handle, U, size_t, size_t, void *, U, const Handle *, Handle *);
  Status (*ReleaseMemObject)(Handle);
  Status (*ReleaseKernel)(Handle);
  Status (*ReleaseProgram)(Handle);
  Status (*ReleaseCommandQueue)(Handle);
  Status (*ReleaseContext)(Handle);
} Api;

static Api cl;
static Handle gpu;
static int checked;

static Handle discover(void) {
#ifdef _WIN32
  HMODULE lib = LoadLibraryExW(L"OpenCL.dll", NULL, LOAD_LIBRARY_SEARCH_SYSTEM32);
  typedef FARPROC Symbol;
#define CL_LOOKUP(name) GetProcAddress(lib, name)
#else
  void *lib = dlopen("libOpenCL.so.1", RTLD_LOCAL | RTLD_NOW);
  typedef void *Symbol;
#define CL_LOOKUP(name) dlsym(lib, name)
#endif
  if (!lib) return NULL;
#define LOAD(name) do { \
  Symbol sym = CL_LOOKUP("cl" #name); \
  if (!sym) goto failed; \
  memcpy(&cl.name, &sym, sizeof sym); \
} while (0)
  LOAD(GetPlatformIDs);
  LOAD(GetDeviceIDs);
  LOAD(CreateContext);
  LOAD(CreateCommandQueue);
  LOAD(CreateProgramWithSource);
  LOAD(BuildProgram);
  LOAD(CreateKernel);
  LOAD(CreateBuffer);
  LOAD(SetKernelArg);
  LOAD(EnqueueNDRangeKernel);
  LOAD(EnqueueReadBuffer);
  LOAD(ReleaseMemObject);
  LOAD(ReleaseKernel);
  LOAD(ReleaseProgram);
  LOAD(ReleaseCommandQueue);
  LOAD(ReleaseContext);
#undef LOAD
  U n = 0;
  if (cl.GetPlatformIDs(0, NULL, &n) || !n || n > 1024) goto failed;
  Handle *ids = lp_calloc(n, sizeof *ids);
  if (!ids) goto failed;
  Handle device = NULL;
  if (!cl.GetPlatformIDs(n, ids, NULL)) {
    for (U i = 0; i < n; ++i) {
      if (!cl.GetDeviceIDs(ids[i], 4, 1, &device, NULL) && device) break;
      device = NULL;
    }
  }
  lp_free(ids);
  if (device) return device;
failed:
#ifdef _WIN32
  FreeLibrary(lib);
#else
  dlclose(lib);
#endif
  return NULL;
}

int64_t larstd_gpu_available(void) {
  enter();
  if (!checked) {
    gpu = getenv("LARPROG_DISABLE_GPU") ? NULL : discover();
    checked = 1;
  }
  leave();
  return gpu != NULL;
}

// The public wrapper copies from validated slices. No device handle or
// pointer crosses the language ABI. Staging is private to each OS thread.
static _Thread_local int64_t *pairs;
static _Thread_local size_t count;

int64_t larstd_gpu_start(int64_t n) {
  if (pairs || n < 1 || (uint64_t)n > SIZE_MAX / 16 || !larstd_gpu_available())
    return 0;
  pairs = lp_calloc((size_t)n, 16);
  if (!pairs) return 0;
  count = (size_t)n;
  return 1;
}

void larstd_gpu_write(int64_t i, int64_t a, int64_t b) {
  if ((uint64_t)i >= count) return;
  pairs[2*i] = a;
  pairs[2*i + 1] = b;
}

int64_t larstd_gpu_read(int64_t i) {
  return (uint64_t)i < count ? pairs[i] : 0;
}

void larstd_gpu_finish(void) {
  lp_free(pairs);
  pairs = NULL;
  count = 0;
}

int64_t larstd_gpu_run(int64_t factor, int64_t product) {
  if (!pairs) return 0;
  static const char kernel[] =
    "__kernel void transform(__global const ulong2 *in, __global ulong *out,"
    " ulong scale, long multiply) {"
    " size_t i = get_global_id(0); ulong2 v = in[i];"
    " out[i] = multiply ? v.x * v.y : v.x * scale + v.y; }";
  const char *src = kernel;
  Handle queue = NULL, code = NULL, op = NULL, input = NULL, output = NULL;
  int ok = 0;
  Handle context = cl.CreateContext(NULL, 1, &gpu, NULL, NULL, NULL);
  if (!context) goto done;
  queue = cl.CreateCommandQueue(context, gpu, 0, NULL);
  if (!queue) goto done;
  code = cl.CreateProgramWithSource(context, 1, &src, NULL, NULL);
  if (!code || cl.BuildProgram(code, 1, &gpu, "", NULL, NULL)) goto done;
  op = cl.CreateKernel(code, "transform", NULL);
  if (!op) goto done;
  // READ_ONLY | COPY_HOST_PTR and WRITE_ONLY, respectively.
  input = cl.CreateBuffer(context, 4 | 32, count * 16, pairs, NULL);
  output = cl.CreateBuffer(context, 2, count * 8, NULL, NULL);
  if (!input || !output) goto done;
  if (cl.SetKernelArg(op, 0, sizeof input, &input) ||
      cl.SetKernelArg(op, 1, sizeof output, &output) ||
      cl.SetKernelArg(op, 2, sizeof factor, &factor) ||
      cl.SetKernelArg(op, 3, sizeof product, &product)) goto done;
  if (cl.EnqueueNDRangeKernel(queue, op, 1, NULL, &count, NULL, 0, NULL, NULL)) goto done;
  ok = !cl.EnqueueReadBuffer(queue, output, 1, 0, count * 8, pairs, 0, NULL, NULL);
done:
  if (output) cl.ReleaseMemObject(output);
  if (input) cl.ReleaseMemObject(input);
  if (op) cl.ReleaseKernel(op);
  if (code) cl.ReleaseProgram(code);
  if (queue) cl.ReleaseCommandQueue(queue);
  if (context) cl.ReleaseContext(context);
  return ok;
}
