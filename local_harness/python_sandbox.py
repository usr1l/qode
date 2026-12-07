"""A standard-library-only Python command in the existing grading isolation model."""

from pathlib import Path
import sys
import sysconfig


def python_command(bwrap, snapshot, source):
    """Expose the interpreter and a frozen workspace, without the host root."""
    version = f'{sys.version_info.major}.{sys.version_info.minor}'
    stdlib = Path(sysconfig.get_path('stdlib')).resolve(strict=True)
    interpreter = Path(sys.executable).resolve(strict=True)
    python = '/python/bin/python3'
    sandbox_stdlib = f'/python/lib/python{version}'
    command = [bwrap, '--tmpfs', '/', '--dir', '/python/bin', '--dir', '/python/lib']
    for directory in ('/usr/lib', '/lib', '/lib64'):
        if Path(directory).is_dir():
            command.extend(['--ro-bind', directory, directory])
    command.extend(['--ro-bind', str(interpreter), python,
                    '--ro-bind', str(stdlib), sandbox_stdlib])
    library = sysconfig.get_config_var('LDLIBRARY')
    library_dir = sysconfig.get_config_var('LIBDIR')
    if library and library_dir:
        library_path = Path(library_dir) / library
        if library_path.is_file():
            library_path = library_path.resolve(strict=True)
            for name in sorted({library, library_path.name}):
                command.extend(['--ro-bind', str(library_path), '/python/lib/' + name])
    for name in ('site-packages', 'dist-packages'):
        if (stdlib / name).exists():
            command.extend(['--tmpfs', sandbox_stdlib + '/' + name,
                            '--remount-ro', sandbox_stdlib + '/' + name])
    command.extend(['--dev', '/dev', '--unshare-pid', '--proc', '/proc', '--die-with-parent',
                    '--unshare-net', '--unshare-ipc', '--unshare-uts', '--tmpfs', '/tmp',
                    '--ro-bind', str(snapshot), '/workspace', '--chdir', '/workspace',
                    '--remount-ro', '/', python, '-I', '-S', '-B', '-c', source])
    return command
