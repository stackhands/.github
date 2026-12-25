#define Py_LIMITED_API 0x030C0000
#include <Python.h>

static PyObject *answer(PyObject *self, PyObject *args) { return PyLong_FromLong(42); }

static PyMethodDef methods[] = {{"answer", answer, METH_NOARGS, NULL}, {NULL}};

static struct PyModuleDef module = {PyModuleDef_HEAD_INIT, "shared_wheels_demo", NULL, 0, methods};

PyMODINIT_FUNC PyInit_shared_wheels_demo(void) { return PyModule_Create(&module); }
