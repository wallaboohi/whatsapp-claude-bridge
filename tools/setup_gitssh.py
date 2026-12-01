"""Owner 01.12: builds ~/gitssh (a msys root: usr/bin + etc) from Git for Windows, so that a bare `ssh` found first on PATH is Git's ssh.
The Windows ssh.exe 9.5 hangs whenever its stdout is a pipe or a file. Run again after a Git update: python tools/setup_gitssh.py"""
import glob
import os
import shutil

G = r"C:\Program Files\Git"
R = os.path.join(os.path.expanduser("~"), "gitssh")
os.makedirs(os.path.join(R, "usr", "bin"), exist_ok=True)
os.makedirs(os.path.join(R, "etc", "ssh"), exist_ok=True)
for f in ["ssh.exe", "ssh-keygen.exe", "scp.exe"] + [os.path.basename(x) for x in glob.glob(os.path.join(G, "usr", "bin", "msys-*.dll"))]:
    s = os.path.join(G, "usr", "bin", f)
    if os.path.exists(s):
        shutil.copy2(s, os.path.join(R, "usr", "bin", f))
for f in ["nsswitch.conf", "passwd", "group", "profile"]:
    s = os.path.join(G, "etc", f)
    if os.path.exists(s):
        shutil.copy2(s, os.path.join(R, "etc", f))
s = os.path.join(G, "etc", "ssh", "ssh_config")
if os.path.exists(s):
    shutil.copy2(s, os.path.join(R, "etc", "ssh", "ssh_config"))
print("ready:", os.path.join(R, "usr", "bin", "ssh.exe"))
