#!/usr/bin/env python3
"""Add fnOS's custom faccessat(dirfd=-21581, mode=0) mountpoint query to 6.1.

fnOS 1.2.1202's libnfile.so is_mountpoint(path, flags) calls:
    faccessat(-21581, path, 0, flags)
and returns `(ret != 0)` as "is a mount point".  Official fnOS 6.18 kernel
implements trim_syscall_faccessat; upstream 6.1 treats -21581 as an invalid
fd/ignores it and performs a plain F_OK check, so a nonexistent `/vol1`
returns -ENOENT and fnOS wrongly reports E_MOUNTPOINT_EXISTS ("挂载点已存在")
on every storage creation.

Implement the expected semantics:
    ret == 0  -> path is NOT a mount point (including nonexistent paths)
    ret != 0  -> path IS a mount point (a mount root or a covered dentry)
"""
import pathlib
import sys


def main():
    if len(sys.argv) != 2:
        raise SystemExit("usage: patch-fnos-mountpoint.py <kernel-src>")
    p = pathlib.Path(sys.argv[1]) / "fs/open.c"
    s = p.read_text()
    old = """static long do_faccessat(int dfd, const char __user *filename, int mode, int flags)
{
\tstruct path path;
\tstruct inode *inode;
\tint res;
\tunsigned int lookup_flags = LOOKUP_FOLLOW;
\tconst struct cred *old_cred = NULL;

\tif (mode & ~S_IRWXO)\t/* where's F_OK, X_OK, W_OK, R_OK? */
\t\treturn -EINVAL;

\tif (flags & ~(AT_EACCESS | AT_SYMLINK_NOFOLLOW | AT_EMPTY_PATH))
\t\treturn -EINVAL;
"""
    new = """/* fnOS 1.2.1202 libnfile.so is_mountpoint(path, flags) calls
 * faccessat(-21581, path, 0, flags) and returns (ret != 0) as the boolean
 * "is a mount point".  Official fnOS kernel implements trim_syscall_faccessat;
 * implement the same contract here: 0 when path is not a mount point
 * (including nonexistent paths), -EEXIST when it is a mount root or covered
 * dentry.  This avoids false E_MOUNTPOINT_EXISTS during storage creation.
 */
#define FNOS_AT_SYSCALL_IS_MOUNTPOINT\t-21581

static long fnos_is_mountpoint(const char __user *filename, int flags)
{
\tstruct path path;
\tstruct fs_struct *fs = current->fs;
\tint res;
\tunsigned int lookup_flags = LOOKUP_FOLLOW;
\tbool is_mnt;

\tif (flags & ~(AT_SYMLINK_NOFOLLOW | AT_EMPTY_PATH))
\t\treturn -EINVAL;
\tif (flags & AT_SYMLINK_NOFOLLOW)
\t\tlookup_flags &= ~LOOKUP_FOLLOW;
\tif (flags & AT_EMPTY_PATH)
\t\tlookup_flags |= LOOKUP_EMPTY;

retry:
\tres = user_path_at(AT_FDCWD, filename, lookup_flags, &path);
\tif (res)
\t\treturn 0; /* nonexistent path is not a mount point */
\tis_mnt = (path.dentry == path.mnt->mnt_root) &&
\t\t !(path.mnt == fs->root.mnt && path.dentry == fs->root.dentry);
\tif (!is_mnt)
\t\tis_mnt = path_is_mountpoint(&path);
\tres = is_mnt ? -EEXIST : 0;
\tpath_put(&path);
\tif (retry_estale(res, lookup_flags)) {
\t\tlookup_flags |= LOOKUP_REVAL;
\t\tgoto retry;
\t}
\treturn res;
}

static long do_faccessat(int dfd, const char __user *filename, int mode, int flags)
{
\tstruct path path;
\tstruct inode *inode;
\tint res;
\tunsigned int lookup_flags = LOOKUP_FOLLOW;
\tconst struct cred *old_cred = NULL;

\tif (dfd == FNOS_AT_SYSCALL_IS_MOUNTPOINT && mode == 0)
\t\treturn fnos_is_mountpoint(filename, flags);

\tif (mode & ~S_IRWXO)\t/* where's F_OK, X_OK, W_OK, R_OK? */
\t\treturn -EINVAL;

\tif (flags & ~(AT_EACCESS | AT_SYMLINK_NOFOLLOW | AT_EMPTY_PATH))
\t\treturn -EINVAL;
"""
    if s.count(old) != 1:
        raise SystemExit("fs/open.c do_faccessat header did not match exactly once")
    s = s.replace(old, new, 1)
    p.write_text(s)
    print("fnOS faccessat mountpoint patch applied to fs/open.c")


if __name__ == "__main__":
    main()
