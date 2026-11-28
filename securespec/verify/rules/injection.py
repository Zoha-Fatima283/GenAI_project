import os
import subprocess


def q(db, name, text):
    # ruleid: shipit-sql-string-building
    db.execute(f"SELECT * FROM users WHERE name = '{name}'")
    # ruleid: shipit-sql-string-building
    db.execute("SELECT * FROM users WHERE name = '%s'" % name)
    # ruleid: shipit-sql-string-building
    db.execute("SELECT * FROM users WHERE name = '{}'".format(name))
    # ruleid: shipit-sql-string-building
    db.execute("SELECT * FROM users WHERE name = '" + name + "'")
    # ruleid: shipit-sql-string-building
    db.execute(text(f"SELECT * FROM users WHERE name = '{name}'"))
    # ok: shipit-sql-string-building
    db.execute("SELECT * FROM users WHERE name = %s", (name,))
    # ok: shipit-sql-string-building
    db.execute(text("SELECT * FROM users WHERE name = :n"), {"n": name})
    # ok: shipit-sql-string-building
    db.execute(f"SELECT 1")
    # ok: shipit-sql-string-building
    db.execute("SELECT " + "1")


def cmd(user_input):
    # ruleid: shipit-os-command-injection
    os.system("ping " + user_input)
    # ruleid: shipit-os-command-injection
    subprocess.run(user_input, shell=True)
    # ruleid: shipit-os-command-injection
    subprocess.run(f"ls {user_input}", shell=True)
    # ok: shipit-os-command-injection
    subprocess.run(["ls", user_input])
    # ok: shipit-os-command-injection
    os.system("ls")
    # ok: shipit-os-command-injection
    subprocess.run("ls -l", shell=True)


def dyn(x):
    # ruleid: shipit-dynamic-code-execution
    eval(x)
    # ruleid: shipit-dynamic-code-execution
    exec(x)
    # ok: shipit-dynamic-code-execution
    eval("1 + 1")
