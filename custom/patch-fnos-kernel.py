#!/usr/bin/env python3
"""Patch fnOS's custom kernel features into upstream Rockchip 6.1.

Applies:
  - `trimacl` mount option accepted on ext4 and btrfs
  - `system.trim_acl` and `system.trim_flags` xattr handlers on ext4/btrfs
    (libtrimacl.so uses them for Windows ACLv2):
      * VFS strips the prefix and passes the suffix ("acl") to handler->get/set
      * ext4: store suffix under EXT4_XATTR_INDEX_SYSTEM (e_name "acl"),
        same layout as the official fnOS kernel (no "system.trim_" prefix
        inside the index-based name)
      * btrfs: btrfs_getxattr()/btrfs_setxattr_trans() expect the full name,
        so rebuild it with xattr_full_name(handler, name) -> "system.trim_acl"
  - `faccessat(-21581, ...)` mountpoint query (libnfile.so is_mountpoint):
    0 = not a mount point, nonzero = is a mount point
  - `faccessat(-21582, ...)` trimacl support query (libtrimacl.so
    is_support_trimacl): 1 = trimacl supported, 0 = not supported
    (positive nonzero is required; -1 causes fnOS service exception)
"""
import pathlib
import sys


def replace_once(s, old, new, what):
    n = s.count(old)
    if n != 1:
        raise SystemExit("patching %s: expected 1 occurrence, found %d" % (what, n))
    return s.replace(old, new, 1)


def patch_ext4_btrfs(root):
    p = root / "fs/ext4/super.c"
    s = p.read_text()
    s = replace_once(s, "\tOpt_usrquota, Opt_grpquota, Opt_prjquota,\n",
                     "\tOpt_usrquota, Opt_grpquota, Opt_prjquota, Opt_trimacl,\n", "ext4 enum")
    s = replace_once(s, '\tfsparam_flag\t("prjquota",\t\tOpt_prjquota),\n',
                     '\tfsparam_flag\t("prjquota",\t\tOpt_prjquota),\n'
                     '\tfsparam_flag\t("trimacl",\t\tOpt_trimacl),\n', "ext4 param spec")
    s = replace_once(s, "\t{Opt_prjquota, EXT4_MOUNT_QUOTA | EXT4_MOUNT_PRJQUOTA,\n"
                        "\t\t\t\t\t\t\tMOPT_SET | MOPT_Q},\n",
                     "\t{Opt_prjquota, EXT4_MOUNT_QUOTA | EXT4_MOUNT_PRJQUOTA,\n"
                        "\t\t\t\t\t\t\tMOPT_SET | MOPT_Q},\n"
                     "\t{Opt_trimacl, 0, 0},\n", "ext4 mount_opts")
    s = replace_once(s, "\tcase Opt_removed:\n"
                        "\t\text4_msg(NULL, KERN_WARNING, \"Ignoring removed %s option\",\n"
                        "\t\t\t param->key);\n"
                        "\t\treturn 0;\n",
                     "\tcase Opt_trimacl:\n"
                     "\t\t/* fnOS per-volume ACL flag: accepted as a no-op */\n"
                     "\t\treturn 0;\n"
                     "\tcase Opt_removed:\n"
                     "\t\text4_msg(NULL, KERN_WARNING, \"Ignoring removed %s option\",\n"
                     "\t\t\t param->key);\n"
                     "\t\treturn 0;\n", "ext4 switch")
    p.write_text(s)

    p = root / "fs/btrfs/super.c"
    s = p.read_text()
    s = replace_once(s, "\tOpt_thread_pool,\n", "\tOpt_thread_pool,\n\tOpt_trimacl,\n", "btrfs enum")
    s = replace_once(s, '\t{Opt_thread_pool, "thread_pool=%u"},\n',
                     '\t{Opt_thread_pool, "thread_pool=%u"},\n'
                     '\t{Opt_trimacl, "trimacl"},\n', "btrfs tokens")
    s = replace_once(s, "\t\tcase Opt_subvol:\n"
                        "\t\tcase Opt_subvol_empty:\n"
                        "\t\tcase Opt_subvolid:\n"
                        "\t\tcase Opt_device:\n",
                     "\t\tcase Opt_trimacl:\n"
                     "\t\t\t/* fnOS per-volume ACL flag: accepted as a no-op */\n"
                     "\t\t\tbreak;\n"
                     "\t\tcase Opt_subvol:\n"
                     "\t\tcase Opt_subvol_empty:\n"
                     "\t\tcase Opt_subvolid:\n"
                     "\t\tcase Opt_device:\n", "btrfs switch")
    p.write_text(s)


def patch_xattrs(root):
    p = root / "fs/ext4/xattr.h"
    s = p.read_text()
    s += """
/* fnOS Windows ACLv2 xattrs stored in EXT4_XATTR_INDEX_SYSTEM (7). */
extern const struct xattr_handler ext4_fnos_trim_xattr_handler;
"""
    p.write_text(s)

    p = root / "fs/ext4/xattr_trusted.c"
    s = p.read_text()
    s = replace_once(s, "const struct xattr_handler ext4_xattr_trusted_handler = {\n",
                     """static int
ext4_fnos_trim_xattr_get(const struct xattr_handler *handler,
			 struct dentry *unused, struct inode *inode,
			 const char *name, void *buffer, size_t size)
{
	if (!capable(CAP_SYS_ADMIN))
		return -EPERM;
	/* VFS passes the name suffix after "system.trim_" (e.g. "acl"). */
	return ext4_xattr_get(inode, EXT4_XATTR_INDEX_SYSTEM,
			      name, buffer, size);
}

static int
ext4_fnos_trim_xattr_set(const struct xattr_handler *handler,
			 struct user_namespace *mnt_userns,
			 struct dentry *unused, struct inode *inode,
			 const char *name, const void *value,
			 size_t size, int flags)
{
	if (!capable(CAP_SYS_ADMIN))
		return -EPERM;
	return ext4_xattr_set(inode, EXT4_XATTR_INDEX_SYSTEM,
			      name, value, size, flags);
}

const struct xattr_handler ext4_fnos_trim_xattr_handler = {
	.prefix = "system.trim_",
	.get = ext4_fnos_trim_xattr_get,
	.set = ext4_fnos_trim_xattr_set,
};

const struct xattr_handler ext4_xattr_trusted_handler = {
""", "ext4 fnos xattr handler")
    p.write_text(s)

    p = root / "fs/ext4/xattr.c"
    s = p.read_text()
    s = replace_once(s, "\t[EXT4_XATTR_INDEX_HURD]\t\t     = &ext4_xattr_hurd_handler,\n",
                     "\t[EXT4_XATTR_INDEX_HURD]\t\t     = &ext4_xattr_hurd_handler,\n"
                     "\t[EXT4_XATTR_INDEX_SYSTEM]\t     = &ext4_fnos_trim_xattr_handler,\n", "ext4 xattr map")
    s = replace_once(s, "\t&ext4_xattr_hurd_handler,\n\tNULL\n",
                     "\t&ext4_xattr_hurd_handler,\n"
                     "\t&ext4_fnos_trim_xattr_handler,\n\tNULL\n", "ext4 xattr handlers")
    p.write_text(s)

    p = root / "fs/btrfs/xattr.c"
    s = p.read_text()
    s = replace_once(s, "const struct xattr_handler *btrfs_xattr_handlers[] = {\n",
                     """static int btrfs_fnos_trim_xattr_get(const struct xattr_handler *handler,
				     struct dentry *unused, struct inode *inode,
				     const char *name, void *buffer, size_t size)
{
	if (!capable(CAP_SYS_ADMIN))
		return -EPERM;
	/* btrfs stores full xattr names: rebuild "system.trim_<suffix>". */
	return btrfs_getxattr(inode, xattr_full_name(handler, name), buffer, size);
}

static int btrfs_fnos_trim_xattr_set(const struct xattr_handler *handler,
				     struct user_namespace *mnt_userns,
				     struct dentry *unused, struct inode *inode,
				     const char *name, const void *buffer,
				     size_t size, int flags)
{
	if (!capable(CAP_SYS_ADMIN))
		return -EPERM;
	if (btrfs_root_readonly(BTRFS_I(inode)->root))
		return -EROFS;
	return btrfs_setxattr_trans(inode, xattr_full_name(handler, name), buffer, size, flags);
}

static const struct xattr_handler btrfs_fnos_trim_xattr_handler = {
	.prefix = "system.trim_",
	.get = btrfs_fnos_trim_xattr_get,
	.set = btrfs_fnos_trim_xattr_set,
};

const struct xattr_handler *btrfs_xattr_handlers[] = {
	&btrfs_fnos_trim_xattr_handler,
""", "btrfs xattr handlers")
    p.write_text(s)


def patch_syscalls(root):
    p = root / "fs/open.c"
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
    new = """/* fnOS 1.2.1202 private faccessat() commands:
 *   dirfd=-21581 : libnfile.so is_mountpoint(path, flags)
 *   dirfd=-21582 : libtrimacl.so is_support_trimacl(path, flags)
 */
#define FNOS_AT_SYSCALL_IS_MOUNTPOINT\t-21581
#define FNOS_AT_SYSCALL_IS_TRIMACL\t-21582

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
\tif (dfd == FNOS_AT_SYSCALL_IS_TRIMACL && mode == 0) {
\t\tstruct path tpath;
\t\tint tres = user_path_at(AT_FDCWD, filename, LOOKUP_FOLLOW, &tpath);
\t\tif (tres)
\t\t\treturn 0; /* nonexistent path: not trimacl */
\t\tpath_put(&tpath);
\t\treturn 1; /* positive nonzero = trimacl supported */
\t}

\tif (mode & ~S_IRWXO)\t/* where's F_OK, X_OK, W_OK, R_OK? */
\t\treturn -EINVAL;

\tif (flags & ~(AT_EACCESS | AT_SYMLINK_NOFOLLOW | AT_EMPTY_PATH))
\t\treturn -EINVAL;
"""
    s = replace_once(s, old, new, "faccessat")
    p.write_text(s)


def main():
    if len(sys.argv) != 2:
        raise SystemExit("usage: patch-fnos-kernel.py <kernel-src>")
    root = pathlib.Path(sys.argv[1])
    patch_ext4_btrfs(root)
    patch_xattrs(root)
    patch_syscalls(root)
    print("fnOS kernel compatibility patches applied")


if __name__ == "__main__":
    main()
