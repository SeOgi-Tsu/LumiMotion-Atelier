"""An OS file lease per project, shared by CLI, Skill and the web server.
The operating system releases it on process exit, even after an interrupted run.
"""

import os

from .vision import NeedReview

if os.name == "nt":
    import msvcrt
else:
    import fcntl


class Lease:
    def __init__(self, folder):
        if not folder.is_dir():
            raise NeedReview("项目不存在。")
        file = folder / ".project.lock"
        if file.is_symlink():
            raise NeedReview("项目锁路径无效。")
        self.file = open(file, "a+b")
        try:
            if os.fstat(self.file.fileno()).st_size == 0:
                self.file.write(b"1")
                self.file.flush()
            self.file.seek(0)
            if os.name == "nt":
                msvcrt.locking(self.file.fileno(), msvcrt.LK_NBLCK, 1)
            else:
                fcntl.flock(self.file.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError:
            self.file.close()
            raise NeedReview("此项目正在另一个进程中制作，请勿重复提交。") from None

    @staticmethod
    def occupied(folder):
        try:
            lease = Lease(folder)
        except (NeedReview, PermissionError):
            return True
        lease.close()
        return False

    def close(self):
        if not self.file.closed:
            self.file.close()
