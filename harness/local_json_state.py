"""Strict local JSON transactions, serialized by a filesystem lock directory.

For a trusted local directory and cooperating writers only. Locks abandoned
by a crashed process fail closed. No distributed consensus, hostile-filesystem
isolation, or protection against a party with direct write access is claimed.
"""
import copy
import errno
import json
import math
import os
import stat
import tempfile
import threading
import time
from contextlib import contextmanager


class LocalStateError(ValueError):
    pass


MAX_BYTES = 16 * 1024 * 1024


def canonical(value):
    def check(x, depth=0):
        if depth > 64:
            raise LocalStateError("JSON nesting bound exceeded")
        if x is None or type(x) in (str,bool,int):
            return
        if type(x) is float and math.isfinite(x):
            return
        if type(x) is list:
            for child in x: check(child,depth+1)
            return
        if type(x) is dict and all(type(k) is str for k in x):
            for child in x.values(): check(child,depth+1)
            return
        raise LocalStateError("finite typed JSON required")
    check(value)
    try:
        out=json.dumps(value,ensure_ascii=False,sort_keys=True,separators=(",",":"),allow_nan=False).encode("utf-8")
    except (ValueError,TypeError,UnicodeError,RecursionError):
        raise LocalStateError("JSON encoding failed") from None
    if len(out)>MAX_BYTES:
        raise LocalStateError("local state exceeds size limit")
    return out


def _pairs(pairs):
    out={}
    for k,v in pairs:
        if k in out: raise LocalStateError("duplicate JSON key")
        out[k]=v
    return out


def text(value, name, max_length=512, allow_empty=False):
    if not isinstance(value,str) or (not allow_empty and not value.strip()) or len(value)>max_length:
        raise LocalStateError("invalid "+name)
    try: value.encode("utf-8")
    except UnicodeError: raise LocalStateError("invalid "+name+" encoding") from None
    return value


def finite_time(value, *, positive=False):
    if type(value) not in (int,float) or not 0<=value<=10**15 or not math.isfinite(value) or (positive and value==0):
        raise LocalStateError("invalid finite time or duration")
    return float(value)


class LocalJsonState:
    def __init__(self,path,default,validate):
        try:
            raw=None if path is None else os.fspath(path)
            if raw is not None and (not isinstance(raw,str) or not raw):
                raise TypeError("invalid path")
            self.path=None if raw is None else os.path.abspath(raw)
        except (TypeError,ValueError):
            raise LocalStateError("invalid local state path") from None
        self._default=default
        self._validate=validate
        self._memory=default()
        self._seen_file=False
        self._thread_lock=threading.RLock()
        if self.path is not None:
            try:os.makedirs(os.path.dirname(self.path),exist_ok=True)
            except OSError:raise LocalStateError("local state directory unavailable") from None
        self.read()

    @contextmanager
    def _lock(self):
        with self._thread_lock:
            if self.path is None:
                yield
                return
            lock=self.path+".lock"
            deadline=time.monotonic()+5
            while True:
                try:
                    os.mkdir(lock,0o700)
                    owned=os.lstat(lock)
                    break
                except OSError as exc:
                    if exc.errno!=errno.EEXIST:
                        raise LocalStateError("cannot acquire local state lock") from None
                    if time.monotonic()>=deadline:
                        raise LocalStateError("local state locked; explicit recovery required")
                    time.sleep(0.01)
            try:
                yield
            finally:
                try:
                    current=os.lstat(lock)
                    if (current.st_dev,current.st_ino)==(owned.st_dev,owned.st_ino):
                        os.rmdir(lock)
                except OSError:
                    pass  # fail-closed on another writer's future acquisition

    def _stat(self):
        try: st=os.lstat(self.path)
        except FileNotFoundError: return None
        if not stat.S_ISREG(st.st_mode) or st.st_nlink!=1:
            raise LocalStateError("local state must be an unlinked regular file")
        return st

    def _load(self):
        if self.path is None:
            obj=copy.deepcopy(self._memory)
            self._validate(obj)
            return obj
        st=self._stat()
        if st is None:
            if self._seen_file:
                raise LocalStateError("committed local state disappeared")
            obj=self._default()
        else:
            self._seen_file=True
            if st.st_size>MAX_BYTES:
                raise LocalStateError("local state exceeds size limit")
            try:
                fd=os.open(self.path,os.O_RDONLY|getattr(os,"O_NOFOLLOW",0)|getattr(os,"O_NONBLOCK",0))
                with os.fdopen(fd,"rb") as f:
                    cur=os.fstat(f.fileno())
                    if (cur.st_dev,cur.st_ino)!=(st.st_dev,st.st_ino) or not stat.S_ISREG(cur.st_mode) or cur.st_nlink!=1:
                        raise LocalStateError("local state identity changed")
                    raw=f.read(MAX_BYTES+1)
                if len(raw)>MAX_BYTES:
                    raise LocalStateError("local state exceeds size limit")
                obj=json.loads(raw.decode("utf-8"),object_pairs_hook=_pairs,
                               parse_constant=lambda _:(_ for _ in ()).throw(LocalStateError("non-finite JSON")))
            except (OSError,ValueError,UnicodeError,RecursionError) as exc:
                if isinstance(exc,LocalStateError): raise
                raise LocalStateError("local state unreadable; refusing reset") from None
        canonical(obj)
        self._validate(obj)
        return obj

    def _write(self,obj):
        self._validate(obj)
        data=canonical(obj)
        if self.path is None:
            self._memory=copy.deepcopy(obj)
            return
        tmp=None
        try:
            with tempfile.NamedTemporaryFile(mode="wb",dir=os.path.dirname(self.path),prefix=".local-state-",delete=False) as f:
                tmp=f.name
                f.write(data);f.flush();os.fsync(f.fileno())
            st=self._stat()
            if st is None and self._seen_file:
                raise LocalStateError("committed local state disappeared")
            os.replace(tmp,self.path)
            self._seen_file=True
            # Best-effort directory sync; power-loss guarantees depend on FS.
            try:
                fd=os.open(os.path.dirname(self.path),os.O_RDONLY)
                try:os.fsync(fd)
                finally:os.close(fd)
            except OSError:pass
        except OSError:
            raise LocalStateError("local state write failed") from None
        finally:
            if tmp is not None:
                try:os.unlink(tmp)
                except FileNotFoundError:pass

    def read(self):
        try:
            with self._lock():return copy.deepcopy(self._load())
        except OSError:raise LocalStateError("local state read failed") from None

    def mutate(self,fn):
        try:
            with self._lock():
                obj=self._load()
                before=canonical(obj)
                result=fn(obj)
                if canonical(obj)!=before:
                    self._write(obj)
                return copy.deepcopy(result)
        except OSError:raise LocalStateError("local state transaction failed") from None
