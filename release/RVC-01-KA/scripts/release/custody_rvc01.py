"""Read-only preflight and independent SFTP custody for the pinned V6 remote."""
import hashlib
import re
import shutil
import stat

from rvc01 import FILES, UNITS, identity, publish, read, safe_name, save

MAX_TRACE = 128*1024**2


def remote_identity(sftp, path, destination=None, limit=MAX_TRACE):
    attrs = sftp.lstat(path)
    if not stat.S_ISREG(attrs.st_mode) or not 0 <= attrs.st_size <= limit:
        raise IOError(f"Nonregular or oversized remote file: {path}")
    with sftp.open(path, "rb") as stream:
        data = stream.read(attrs.st_size+1)
    after = sftp.lstat(path)
    if (len(data) != attrs.st_size or after.st_size != attrs.st_size or
            not stat.S_ISREG(after.st_mode) or getattr(attrs,"st_mtime",None)!=getattr(after,"st_mtime",None)):
        if destination is not None:
            publish(destination.with_suffix(destination.suffix+".partial"), data)
        raise IOError(f"Remote file changed during copy: {path}")
    digest = {"sha256": hashlib.sha256(data).hexdigest(), "bytes": len(data)}
    if destination is not None:
        publish(destination, data)
        if identity(destination) != digest:
            raise IOError(f"Local bytes do not match streamed copy: {path}")
    return digest


def pin_remote(remote, parent, expected):
    result = {}
    for name, local in expected.items():
        remote_bytes = remote_identity(remote.sftp, parent+"/"+name, limit=8*1024**2)
        if remote_bytes != local:
            raise IOError(f"Remote binary differs: {name}")
        result[name] = remote_bytes
    return result


def ensure_idle(remote):
    output, rc = remote.command("pidin ar",20)
    if rc or not re.search(r"(?m)^\s*\d+\s+\S",output):
        raise RuntimeError("Cannot establish target process state with pidin ar")
    processes = [line for line in output.splitlines() if re.match(r"^\s*\d+\s",line)]
    if any(re.search(r"\bevg_qnx_rt_app(?:_endurance|_wake_test)?\b",line) for line in processes):
        raise RuntimeError("An existing EVG process is active; confirm state on the VM")
    return output


def unit_checks(remote, parent, folder):
    for name, marker in UNITS.items():
        output, rc = remote.command(f"{parent}/{name} 2>&1",45)
        publish(folder/(name+".txt"), output.encode())
        save(folder/(name+".json"), {"exit": rc, "required_stdout": marker, "stdout_stderr": "combined"})
        if rc or marker not in output:
            raise RuntimeError(f"Native component check failed: {name}")


class AttemptRemote:
    """Expose the subset of Remote used by V6.run_one; enforce one launch and custody."""
    def __init__(self, remote, v6, job, attempt, sessions):
        self.remote, self.v6, self.job, self.attempt = remote, v6, job, attempt
        self.sessions = sessions
        self.name = self.session = self.tag = self.finished = None

    def launch(self, command):
        if self.name is not None:
            raise RuntimeError("Repeated launch forbidden")
        match = re.search(r" && mkdir ([A-Za-z0-9_.-]+) && ",command)
        if not match:
            raise ValueError("Unrecognized V6 launch command")
        name = safe_name(match[1])
        fields = name.split("_")
        sid = int(fields[1])
        job = self.job
        if ((sid == 0) != (job.peer == "none") or sid and sid in self.sessions
                or fields[0] != job.case):
            raise ValueError("Unexpected or duplicate session")
        binary, expected = self.v6.make_command(job.case, job.seconds, job.drive, 3, sid, name, priority=22)
        if binary != job.binary or command != expected:
            raise ValueError("Native command differs from pinned plan")
        self.name, self.session = name, sid
        if sid:
            self.sessions.add(sid)
        save(self.attempt/"launch_intent.json", {"session": str(sid), "directory": name, "command": command})
        self.tag = self.remote.launch(command)
        return self.tag

    def poll(self, tag):
        if tag != self.tag:
            raise ValueError("Unexpected completion token")
        done = self.remote.poll(tag)
        if done is not None:
            self.finished = done
        return done

    def collect(self, path, local):
        if self.finished is None or path != f"{self.v6.REMOTE}/{self.name}" or local != self.attempt/self.name:
            raise ValueError("Trace collection lacks a matching completed launch")
        if not stat.S_ISDIR(self.remote.sftp.lstat(path).st_mode):
            raise ValueError("Trace directory is not a real directory")
        result = {}
        errors = {}
        for file in FILES:
            try:
                local_file = local/file
                if local_file.exists():
                    raise IOError("Refusing to overwrite an existing trace")
                first = remote_identity(self.remote.sftp,path+"/"+file,local_file)
                second = remote_identity(self.remote.sftp,path+"/"+file)
                actual = identity(local_file)
                result[file] = {"local": actual,"remote": second}
                if first != second or actual != second or not first["bytes"]:
                    raise IOError("Empty trace or SHA-256 mismatch")
            except (OSError,ValueError) as exc:
                errors[file] = str(exc)
        save(local/"trace_manifest.json", {"status": "INCOMPLETE" if errors else "VERIFIED",
                                            "remote_directory": path, "files": result, "errors": errors,
                                            "completion_marker": self.tag, "exit": self.finished[1]})
        return [f"{file}: {error}" for file,error in errors.items()]

    def reclaim(self, local):
        ensure_idle(self.remote)
        trace = read(local/"trace_manifest.json")
        if self.finished is None or trace["status"]!="VERIFIED" or set(trace["files"])!=set(FILES):
            raise ValueError("Verified complete custody required before reclaim")
        folder = f"{self.v6.REMOTE}/{safe_name(self.name)}"
        for name in FILES:
            verified = trace["files"][name]
            if identity(local/name) != verified["local"] or remote_identity(self.remote.sftp,folder+"/"+name)!=verified["remote"]:
                raise IOError("Evidence changed; reclaim stopped")
        save(self.attempt/"reclaim_intent.json", {"paths": [folder+"/"+name for name in FILES]})
        # The target directory is root protected; use the existing root shell for exact paths.
        response, rc = self.remote.command("rm "+" ".join(folder+"/"+name for name in FILES),30)
        remaining = {entry.filename for entry in self.remote.sftp.listdir_attr(folder)}
        remaining_traces = sorted(remaining.intersection(FILES))
        save(self.attempt/"reclaim_result.json", {"exit": rc, "remaining": remaining_traces, "console": response})
        if rc or remaining_traces:
            raise IOError("Reclaim did not finish; verified local copies retained")


def disk_check(remote,v6,host,seconds):
    local = shutil.disk_usage(host).free
    free, output = remote.free_bytes()
    needed = v6.required_bytes(seconds)
    return {"host_free_bytes": local,"target_free_bytes": free, "target_required_bytes": needed,
            "df": output, "pass": local>=1024**3 and free>=needed}
