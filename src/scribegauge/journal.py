"""Small transactional journal for distinct optical and workshop streams."""
from contextlib import contextmanager
from fractions import Fraction
from hashlib import sha256
import json
from pathlib import Path
import re
import sqlite3


class Refusal(ValueError):
    pass


def code(value):
    if not isinstance(value,str) or not re.fullmatch(r'[a-z][a-z0-9-]{0,51}',value):
        raise Refusal('expected a workshop identifier')
    return value


def quantity(value):
    try:
        if type(value) not in (int,str) or (isinstance(value,str) and len(value)>48):
            raise ValueError
        return Fraction(value)
    except (ValueError,ZeroDivisionError) as exc:
        raise Refusal('expected an exact rational reading') from exc


def tick(value, minimum=0, maximum=1000000):
    if type(value) is not int or not minimum<=value<=maximum:
        raise Refusal(f'tick or count must be between {minimum} and {maximum}')
    return value


def fields(value,*names):
    if not isinstance(value,dict) or set(value)!=set(names):
        raise Refusal('expected fields '+', '.join(names))
    return value


def many(raw,maximum=30000):
    if not isinstance(raw,list) or len(raw)>maximum:
        raise Refusal('expected a bounded ordered array')
    return raw


def wire(doc):
    return json.dumps(doc,separators=(',',':'),ensure_ascii=False,sort_keys=True)


def tag(doc):
    return sha256(wire(doc).encode()).hexdigest()


def read(file):
    return json.loads(Path(file).read_text(encoding='utf-8'))


SCHEMA = '''CREATE TABLE IF NOT EXISTS actions (
    seq INTEGER PRIMARY KEY, stream TEXT NOT NULL, name TEXT NOT NULL,
    body TEXT NOT NULL, UNIQUE (stream,name));
    CREATE INDEX IF NOT EXISTS timeline ON actions(stream,seq);'''


class Journal:
    def __init__(self,path):
        room = Path(path)
        room.mkdir(parents=True,exist_ok=True)
        self.path = room/'scribe.sqlite3'
        with self.edit() as log:
            if log.db.execute('PRAGMA user_version').fetchone()[0]==0:
                log.db.executescript(SCHEMA)
                log.db.execute('PRAGMA user_version=1')

    @contextmanager
    def edit(self,write=False):
        db = sqlite3.connect(self.path,isolation_level=None,timeout=5)
        try:
            db.execute('BEGIN IMMEDIATE' if write else 'BEGIN')
            yield Entries(db)
            if db.in_transaction:
                db.commit()
        except BaseException:
            db.rollback()
            raise
        finally:
            db.close()


class Entries:
    def __init__(self,db):
        self.db = db

    def find(self,stream,name):
        hit = self.db.execute('SELECT body FROM actions WHERE stream=? AND name=?',(stream,name)).fetchone()
        return json.loads(hit[0]) if hit else None

    def get(self,stream,name):
        row = self.find(stream, name)
        if row is None:
            raise Refusal(f'{name} is not registered in {stream}')
        return row

    def put(self,stream,name,body):
        existing = self.find(stream,name)
        if existing is not None:
            if existing!=body:
                raise Refusal(f'{name} has already recorded different evidence in {stream}')
            return False
        self.db.execute('INSERT INTO actions(stream,name,body) VALUES(?,?,?)',(stream,name,wire(body)))
        return True

    def rows(self,stream,after=0,limit=-1):
        query = 'SELECT seq, name, body FROM actions WHERE stream=? AND seq>? ORDER BY seq LIMIT ?'
        return [(seq,name,json.loads(body)) for seq,name,body in self.db.execute(query,(stream,after,limit))]
