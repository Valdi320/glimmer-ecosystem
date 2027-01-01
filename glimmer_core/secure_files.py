"""Path operations anchored to directory FDs, no symlink traversal after validation."""
import contextlib,os,pathlib,stat,hashlib,uuid
_HOME=pathlib.Path.home()
_HOME_ROOT=_HOME.resolve().parts
class FileChanged(ValueError):
    """El descriptor ya no identifica la misma versión del archivo."""

@contextlib.contextmanager
def directory_fd(path):
    p=path if isinstance(path,pathlib.Path) else pathlib.Path(path)
    parts=p.parts
    if not p.is_absolute() or '..' in parts:raise ValueError('Ruta absoluta normalizada requerida.')
    # Sólo se resuelve el alias del HOME del proceso. En cada acceso se
    # vuelven a abrir todos los directorios reales, sin seguir enlaces.
    if parts[:len(_HOME.parts)]==_HOME.parts:parts=_HOME_ROOT+parts[len(_HOME.parts):]
    flags=os.O_RDONLY|os.O_DIRECTORY|os.O_NOFOLLOW
    fd=os.open('/',flags)
    try:
        for part in parts[1:]:
            nextfd=os.open(part,flags,dir_fd=fd);os.close(fd);fd=nextfd
        yield fd
    finally:os.close(fd)
def _identity(st):
    return st.st_dev,st.st_ino,st.st_size,st.st_mtime_ns,st.st_ctime_ns
def _read(fd,maximum,*,private=False):
    st=os.fstat(fd)
    if not stat.S_ISREG(st.st_mode) or st.st_size>maximum:raise ValueError('Archivo regular dentro del límite requerido.')
    if private and (st.st_uid!=os.getuid() or st.st_mode&0o077):raise ValueError('Archivo privado requerido.')
    data=bytearray()
    while len(data)<=maximum:
        b=os.read(fd,min(65536,maximum+1-len(data)))
        if not b:break
        data.extend(b)
    if len(data)>maximum:raise ValueError('Archivo demasiado grande.')
    end=os.fstat(fd)
    if _identity(st)!=_identity(end):raise FileChanged('El archivo cambió durante la lectura.')
    return bytes(data),st
def read_at(parent,name,maximum,*,private=False,with_stat=False):
    if name in ('','.','..') or '/' in name:raise ValueError('Se requiere un nombre de archivo sin ruta.')
    fd=os.open(name,os.O_RDONLY|os.O_NOFOLLOW|os.O_NONBLOCK,dir_fd=parent)
    try:data,st=_read(fd,maximum,private=private)
    finally:os.close(fd)
    now=os.stat(name,dir_fd=parent,follow_symlinks=False)
    if _identity(st)!=_identity(now):raise FileChanged('El archivo cambió durante la lectura.')
    return (data,st) if with_stat else data
def read(path,maximum):
    p=pathlib.Path(path)
    with directory_fd(p.parent) as parent:return read_at(parent,p.name,maximum)
def read_prefix(path,maximum):
    p=pathlib.Path(path)
    with directory_fd(p.parent) as parent:
        fd=os.open(p.name,os.O_RDONLY|os.O_NOFOLLOW|os.O_NONBLOCK,dir_fd=parent)
        try:
            st=os.fstat(fd)
            if not stat.S_ISREG(st.st_mode):raise ValueError('Archivo regular requerido.')
            data=bytearray()
            while len(data)<maximum:
                b=os.read(fd,min(65536,maximum-len(data)))
                if not b:break
                data.extend(b)
            end=os.fstat(fd)
            if _identity(st)!=_identity(end) or _identity(st)!=_identity(os.stat(p.name,dir_fd=parent,follow_symlinks=False)):raise ValueError('El archivo cambió durante la lectura.')
            return bytes(data)
        finally:os.close(fd)
def write_new(path,data,mode=0o600):
    p=pathlib.Path(path)
    with directory_fd(p.parent) as parent:
        fd=os.open(p.name,os.O_WRONLY|os.O_CREAT|os.O_EXCL|os.O_NOFOLLOW,mode,dir_fd=parent)
        st=os.fstat(fd)
        try:
            with os.fdopen(fd,'wb') as out:out.write(data);out.flush();os.fsync(out.fileno())
        except BaseException:
            try:now=os.stat(p.name,dir_fd=parent,follow_symlinks=False)
            except OSError:now=None
            if now and (st.st_dev,st.st_ino)==(now.st_dev,now.st_ino):os.unlink(p.name,dir_fd=parent)
            raise
        now=os.stat(p.name,dir_fd=parent,follow_symlinks=False)
        if (st.st_dev,st.st_ino)!=(now.st_dev,now.st_ino) or now.st_size!=len(data):raise ValueError('Archivo creado pero ruta cambió antes de verificar; no afirmo éxito.')
        verified=os.open(p.name,os.O_RDONLY|os.O_NOFOLLOW|os.O_NONBLOCK,dir_fd=parent)
        try:actual,checked=_read(verified,len(data))
        finally:os.close(verified)
        if actual!=data or _identity(checked)!=_identity(os.stat(p.name,dir_fd=parent,follow_symlinks=False)) or (st.st_dev,st.st_ino)!=(checked.st_dev,checked.st_ino):raise ValueError('Archivo creado pero contenido o ruta cambiaron; no afirmo éxito.')
        os.fsync(parent)
    return len(data),hashlib.sha256(data).hexdigest()
def mkdir(path):
    p=pathlib.Path(path)
    with directory_fd(p.parent) as parent:os.mkdir(p.name,mode=0o700,dir_fd=parent);os.fsync(parent)
def replace(path,before,after):
    p=pathlib.Path(path)
    with directory_fd(p.parent) as parent:
        fd=os.open(p.name,os.O_RDONLY|os.O_NOFOLLOW|os.O_NONBLOCK,dir_fd=parent)
        try:data,st=_read(fd,256000)
        finally:os.close(fd)
        if data!=before:raise ValueError('El archivo cambió antes de aplicar.')
        tmp='.glimmer-edit-'+uuid.uuid4().hex;fd=os.open(tmp,os.O_CREAT|os.O_EXCL|os.O_WRONLY|os.O_NOFOLLOW,st.st_mode&0o777,dir_fd=parent)
        try:
            with os.fdopen(fd,'wb') as f:f.write(after);f.flush();os.fsync(f.fileno())
            check=os.open(p.name,os.O_RDONLY|os.O_NOFOLLOW|os.O_NONBLOCK,dir_fd=parent)
            try:latest,now=_read(check,256000)
            finally:os.close(check)
            if latest!=before or (now.st_dev,now.st_ino)!=(st.st_dev,st.st_ino):raise ValueError('El archivo cambió antes de aplicar.')
            os.replace(tmp,p.name,src_dir_fd=parent,dst_dir_fd=parent);os.fsync(parent)
            check=os.open(p.name,os.O_RDONLY|os.O_NOFOLLOW|os.O_NONBLOCK,dir_fd=parent)
            try:actual,verified=_read(check,len(after))
            finally:os.close(check)
            if actual!=after or _identity(verified)!=_identity(os.stat(p.name,dir_fd=parent,follow_symlinks=False)):raise ValueError('Edición aplicada pero no verificable; se conserva el respaldo.')
        finally:
            try:os.unlink(tmp,dir_fd=parent)
            except FileNotFoundError:pass

def transfer_verified(source,destination,expected_sha,move=False,maximum=64*1024*1024):
    """Deprecated copy-only compatibility wrapper; never removes a source.

    Use file-ops preview/apply for new integrations. The former move branch
    cannot make Linux path rename conditional on the approved source inode.
    """
    from . import file_ops
    if move is not False:raise ValueError('Use reviewed copy and manage the source manually.')
    if type(maximum) is not int or maximum<1:raise ValueError('Invalid copy bound.')
    src=pathlib.Path(source);dst=pathlib.Path(destination)
    request={'action':'copy','source_root':str(src.parent),'source':src.name,'destination_root':str(dst.parent),'destination':dst.name}
    review=file_ops.preview(request)
    if review['source']['sha256']!=expected_sha or review['source']['bytes']>min(maximum,file_ops.MAX_FILE):raise ValueError('Source changed or exceeds bound.')
    result=file_ops.apply(request,review['approval'],confirm=True)
    return result['bytes'],result['sha256'],True


def patch_identity(st):
    """Version identity and ownership for a cooperating guarded patch."""
    return (*_identity(st), st.st_mode, st.st_uid, st.st_gid, st.st_nlink)


def patch_read_at(parent, name, maximum):
    """Read an existing user-owned single-link ordinary text candidate.

    Refuse unusual metadata rather than silently losing it during replacement.
    An ordinary inherited SELinux label is allowed only if replacement matches.
    """
    if name in ('', '.', '..') or '/' in name or '\\' in name:
        raise ValueError('Single existing filename required.')
    fd = os.open(name, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK, dir_fd=parent)
    try:
        data, st = _read(fd, maximum)
        if st.st_uid != os.getuid() or st.st_nlink != 1 or st.st_mode & 0o7022:
            raise ValueError('Unsafe ownership, links or mode.')
        attrs = os.listxattr(fd)
        if set(attrs) - {'security.selinux'}:
            raise ValueError('Extended metadata not supported for guarded replacement.')
        label = os.getxattr(fd, 'security.selinux') if 'security.selinux' in attrs else None
        if patch_identity(st) != patch_identity(os.fstat(fd)):
            raise FileChanged('Target changed during metadata verification.')
    finally:
        os.close(fd)
    if patch_identity(st) != patch_identity(os.stat(name, dir_fd=parent, follow_symlinks=False)):
        raise FileChanged('Target changed during read.')
    return data, st, label


def patch_replace_at(parent, name, before, after, expected, label, maximum, check_scope):
    """Atomic replacement within pinned parent; caller holds cooperating lock.

    No re-opening a target pathname parent. Linux rename is atomic but not a
    compare-and-swap against non-cooperating same-UID writers; fail on every
    observable change, verify final identity and never automatically retry.
    """
    data, st, actual_label = patch_read_at(parent, name, maximum)
    if data != before or patch_identity(st) != patch_identity(expected) or actual_label != label:
        raise FileChanged('Target changed before applying.')
    if not isinstance(after, bytes) or len(after) > maximum:
        raise ValueError('Invalid replacement size.')
    tmp = '.glimmer-edit-' + uuid.uuid4().hex
    fd = os.open(tmp, os.O_CREAT | os.O_EXCL | os.O_WRONLY | os.O_NOFOLLOW, 0o600, dir_fd=parent)
    created = os.fstat(fd)
    try:
        with os.fdopen(fd, 'wb') as f:
            if created.st_gid != st.st_gid:
                os.fchown(f.fileno(), -1, st.st_gid)
            os.fchmod(f.fileno(), stat.S_IMODE(st.st_mode))
            f.write(after)
            f.flush()
            os.fsync(f.fileno())
        prepared, temp_stat, temp_label = patch_read_at(parent, tmp, maximum)
        if (prepared != after or temp_label != label or
            (temp_stat.st_uid, temp_stat.st_gid, temp_stat.st_mode) != (st.st_uid, st.st_gid, st.st_mode) or
            (created.st_dev, created.st_ino) != (temp_stat.st_dev, temp_stat.st_ino)):
            raise ValueError('Replacement metadata or content differs.')
        check_scope()
        latest, now, latest_label = patch_read_at(parent, name, maximum)
        if latest != before or patch_identity(now) != patch_identity(expected) or latest_label != label:
            raise FileChanged('Target changed before atomic replacement.')
        if patch_identity(temp_stat) != patch_identity(os.stat(tmp, dir_fd=parent, follow_symlinks=False)):
            raise FileChanged('Prepared replacement changed.')
        os.replace(tmp, name, src_dir_fd=parent, dst_dir_fd=parent)
        os.fsync(parent)
        actual, final, final_label = patch_read_at(parent, name, maximum)
        if (actual != after or final_label != label or
            (final.st_dev, final.st_ino) != (temp_stat.st_dev, temp_stat.st_ino) or
            (final.st_uid, final.st_gid, final.st_mode) != (st.st_uid, st.st_gid, st.st_mode)):
            raise FileChanged('Replacement outcome not verified; inspect target, do not retry automatically.')
        check_scope()
    finally:
        try:
            remaining = os.stat(tmp, dir_fd=parent, follow_symlinks=False)
        except FileNotFoundError:
            pass
        else:
            if (remaining.st_dev, remaining.st_ino) == (created.st_dev, created.st_ino):
                os.unlink(tmp, dir_fd=parent)


def patch_require_absent(parent, name):
    """Refuse any extant name, including a dangling symlink."""
    if name in ('', '.', '..') or '/' in name or '\\' in name:
        raise ValueError('Single new filename required.')
    try:
        os.stat(name, dir_fd=parent, follow_symlinks=False)
    except FileNotFoundError:
        return
    raise FileExistsError('Destination already exists; no replacement was requested.')


def _patch_rename_noreplace(parent, source, destination):
    """Linux atomic no-clobber publication; no unsafe fallback."""
    import ctypes
    libc = ctypes.CDLL(None, use_errno=True)
    rename = getattr(libc, 'renameat2', None)
    if rename is None:
        raise ValueError('Atomic no-overwrite publication unavailable.')
    rename.argtypes = [ctypes.c_int, ctypes.c_char_p, ctypes.c_int, ctypes.c_char_p, ctypes.c_uint]
    rename.restype = ctypes.c_int
    if rename(parent, os.fsencode(source), parent, os.fsencode(destination), 1) != 0:
        error = ctypes.get_errno()
        raise OSError(error, os.strerror(error))


def patch_create_at(parent, name, data, expected_gid, maximum, check_scope):
    """Publish verified complete private bytes to an ABSENT name under pinned FD.

    Refuse if Linux/filesystem has no renameat2(RENAME_NOREPLACE). Never
    overwrite, remove or retry a published target, even on verification error.
    """
    patch_require_absent(parent, name)
    if not isinstance(data, bytes) or not 1 <= len(data) <= maximum:
        raise ValueError('Invalid creation size.')
    tmp = '.glimmer-create-' + uuid.uuid4().hex
    fd = os.open(tmp, os.O_CREAT | os.O_EXCL | os.O_WRONLY | os.O_NOFOLLOW, 0o600, dir_fd=parent)
    created = os.fstat(fd)
    try:
        with os.fdopen(fd, 'wb') as f:
            os.fchmod(f.fileno(), 0o600)
            f.write(data)
            f.flush()
            os.fsync(f.fileno())
        prepared, temp_stat, temp_label = patch_read_at(parent, tmp, maximum)
        if (prepared != data or (temp_stat.st_uid, temp_stat.st_gid, stat.S_IMODE(temp_stat.st_mode))
            != (os.getuid(), expected_gid, 0o600) or
            (created.st_dev, created.st_ino) != (temp_stat.st_dev, temp_stat.st_ino)):
            raise ValueError('Prepared file metadata or content differs.')
        check_scope()
        patch_require_absent(parent, name)
        if patch_identity(temp_stat) != patch_identity(os.stat(tmp, dir_fd=parent, follow_symlinks=False)):
            raise FileChanged('Prepared file changed.')
        _patch_rename_noreplace(parent, tmp, name)
        os.fsync(parent)
        actual, final, final_label = patch_read_at(parent, name, maximum)
        if (data != actual or final_label != temp_label or
            (final.st_dev, final.st_ino) != (temp_stat.st_dev, temp_stat.st_ino) or
            (final.st_uid, final.st_gid, stat.S_IMODE(final.st_mode)) != (os.getuid(), expected_gid, 0o600)):
            raise FileChanged('Creation outcome not verified; inspect target, do not retry automatically.')
        check_scope()
        return final_label
    finally:
        try:
            remaining = os.stat(tmp, dir_fd=parent, follow_symlinks=False)
        except FileNotFoundError:
            pass
        else:
            if (remaining.st_dev, remaining.st_ino) == (created.st_dev, created.st_ino):
                os.unlink(tmp, dir_fd=parent)
