__all__ = [
    'get_python_inc',
    'get_config_var',
    'get_python_version',
    'PREFIX',
    'get_python_lib',
    'get_config_vars',
]

import os
import sys

if sys.version_info < (3, 12):
    from distutils.sysconfig import *
else:
    from sysconfig import *

    PREFIX = get_config_var('prefix')

    def get_python_inc(plat_specific=False):
        path_name = 'platinclude' if plat_specific else 'include'
        return get_path(path_name)

    def get_python_lib(plat_specific=False, standard_lib=False):
        if standard_lib:
            path_name = 'stdlib'
            if plat_specific:
                path_name = 'plat' + path_name
        elif plat_specific:
            path_name = 'platlib'
        else:
            path_name = 'purelib'
        return get_path(path_name)


def get_python_shared_libdir():
    """Find libpython when Linux CPython was moved after installation."""
    configured = get_config_var('LIBDIR')
    library = get_config_var('LDLIBRARY')
    if sys.platform != 'linux' or not configured or not library:
        return configured

    def contains_library(directory):
        if os.path.isfile(os.path.join(directory, library)):
            return True
        arch = get_config_var('MULTIARCH')
        return bool(arch and os.path.isfile(os.path.join(directory, arch, library)))

    if contains_library(configured):
        return configured
    relocated = os.path.join(sys.base_exec_prefix, getattr(sys, 'platlibdir', 'lib'))
    return relocated if contains_library(relocated) else configured
