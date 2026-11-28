import marshal
import pickle

import yaml


def loads(raw, fh):
    # ruleid: shipit-unsafe-deserialization
    pickle.loads(raw)
    # ruleid: shipit-unsafe-deserialization
    pickle.load(fh)
    # ruleid: shipit-unsafe-deserialization
    marshal.loads(raw)
    # ruleid: shipit-unsafe-deserialization
    yaml.load(raw)
    # ruleid: shipit-unsafe-deserialization
    yaml.load(raw, Loader=yaml.Loader)
    # ruleid: shipit-unsafe-deserialization
    yaml.unsafe_load(raw)
    # ok: shipit-unsafe-deserialization
    yaml.safe_load(raw)
    # ok: shipit-unsafe-deserialization
    yaml.load(raw, Loader=yaml.SafeLoader)
