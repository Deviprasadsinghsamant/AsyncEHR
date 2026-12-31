"""Server-side clinic namespaces. Default clinic keeps existing document keys."""

import os
import re
from contextvars import ContextVar

clinic = ContextVar("clinic", default="")
CODE = re.compile(r"org-[a-f0-9]{12}")
OWNERS = "org-owners"
DIRECTORY = "org-directory"


def cookie_name(base):
    code = clinic.get()
    return base + "-" + code if code else base


def default_id():
    return os.environ.get("CLINIC_ID", "asyncbros")


class Foreign(tuple):
    """An address in another clinic. Only agreed clinic links may create one."""


def foreign(code, name):
    return Foreign((code, name))


def key(code, name):
    if isinstance(name, Foreign):
        return key(*name)
    return (code, name) if code and code != default_id() else name


class ScopedStore:
    def __init__(self, root, code):
        self.root = root
        self.code = code

    def run(self, callback):
        def scoped(get, put):
            def read(name):
                return get(key(self.code, name))

            def write(name, value):
                put(key(self.code, name), value)

            if hasattr(get, "many"):

                def many(names):
                    rows = get.many([key(self.code, n) for n in names])
                    return {n: rows.get(key(self.code, n)) for n in names}

                read.many = many
            return callback(read, write)

        return self.root.run(scoped)


def scope(root, code):
    return ScopedStore(root, code) if code and code != default_id() else root
