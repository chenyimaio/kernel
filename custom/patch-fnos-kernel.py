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
  - fnOS 1.2.1202 private VFS syscalls carried in faccessat()'s dirfd argument
    (see include/linux/trimvfs.h in the official 6.18.18.c1276-trim headers):
      dirfd=-21586  trim_syscall_faccessat(struct trim_access_t*, mode, flags)
      dirfd=-21585  trim_syscall_realpath(struct trim_realpath_t*)
      dirfd=-21584  trim_syscall_set_external_disk_access(mode)
      dirfd=-21583  trim_syscall_get_external_disk_access()
      dirfd=-21582  trim_syscall_is_trimacl(path)   -> 1/0 (volume root xattr)
      dirfd=-21581  trim_syscall_is_mountpoint(path) -> 1 if mountpoint, 0 if not
      dirfd=-21580  trim_syscall_set_ro_stat(path)
      dirfd=-21579  trim_syscall_get_perm(struct trim_access_t*) -> perm mask
      dirfd=-21578  (reserved, -EOPNOTSUPP)
      dirfd=-21577  trim_syscall_may_delete(struct trim_access_t*)
      dirfd=-21576  trim_syscall_get_trimacl_xattr(struct trim_get_trimacl_xattr_t*)
      dirfd=-21575  trim_syscall_get_posix_mode(path) -> st_mode
    Semantics are approximated from the POSIX mode bits / owner / groups
    because the full fnOS trim_acl engine is a separate 250KB patch stack.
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


FNOS_TRIM_SHIM_C = """/* ==== fnOS 1.2.1202 private faccessat() commands (dirfd carries command) ==== */
#define FNOS_TRIM_SYS_FACCESSAT		-21586
#define FNOS_TRIM_SYS_REALPATH		-21585
#define FNOS_TRIM_SYS_SET_EXT_ACCESS	-21584
#define FNOS_TRIM_SYS_GET_EXT_ACCESS	-21583
#define FNOS_TRIM_SYS_IS_TRIMACL	-21582
#define FNOS_TRIM_SYS_IS_MOUNTPOINT	-21581
#define FNOS_TRIM_SYS_SET_RO_STAT	-21580
#define FNOS_TRIM_SYS_GET_PERM		-21579
#define FNOS_TRIM_SYS_MAY_DELETE	-21577
#define FNOS_TRIM_SYS_GET_TRIMACL_XATTR	-21576
#define FNOS_TRIM_SYS_GET_POSIX_MODE	-21575
#define FNOS_TRIM_SYS_FIRST		-21586
#define FNOS_TRIM_SYS_LAST		-21571

#define FNOS_TA_CURRENT_USER		(1u << 7)
#define FNOS_TRIM_XATTR_FLAG_FD		(1u << 30)

struct fnos_trim_access {
	const char __user *filename;
	unsigned int flags;
	uid_t uid;
	unsigned int gid_count;
	gid_t *gids;
};

struct fnos_trim_realpath {
	const char __user *filename;
	char __user *resolved;
};

struct fnos_trim_xattr_req {
	const char __user *filename;
	void __user *buffer;
	size_t buffer_size;
	int fd;
	unsigned int flags;
};

static unsigned int fnos_ext_disk_access;

static long fnos_is_mountpoint(const char __user *filename, int flags)
{
	struct path path;
	int res;
	unsigned int lookup_flags = LOOKUP_FOLLOW;
	bool is_mnt;

	if (flags & ~(AT_SYMLINK_NOFOLLOW | AT_EMPTY_PATH))
		return -EINVAL;
	if (flags & AT_SYMLINK_NOFOLLOW)
		lookup_flags &= ~LOOKUP_FOLLOW;
	if (flags & AT_EMPTY_PATH)
		lookup_flags |= LOOKUP_EMPTY;

retry:
	res = user_path_at(AT_FDCWD, filename, lookup_flags, &path);
	if (res)
		return 0; /* nonexistent path is not a mount point */
	/* Same result as the official kernel: the fs root ("/") and every
	 * mount root answer 1, ordinary directories inside answer 0.
	 */
	is_mnt = (path.dentry == path.mnt->mnt_root) ||
		 path_is_mountpoint(&path);
	res = is_mnt ? 1 : 0;
	path_put(&path);
	if (retry_estale(res, lookup_flags)) {
		lookup_flags |= LOOKUP_REVAL;
		goto retry;
	}
	return res;
}

/* POSIX mode-bit permission check for the target identity in ta. */
static int fnos_trim_perm_check(struct inode *inode, int mask, kuid_t uid,
				bool is_current, unsigned int gid_count,
				const gid_t *gids)
{
	umode_t mode = inode->i_mode;
	unsigned int bits;

	if (uid_eq(uid, GLOBAL_ROOT_UID))
		return 0;
	if (uid_eq(uid, inode->i_uid)) {
		bits = (mode >> 6) & 7;
	} else {
		bool in_group = false;

		if (is_current) {
			in_group = in_group_p(inode->i_gid);
		} else {
			gid_t igid = from_kgid(&init_user_ns, inode->i_gid);
			unsigned int i;

			for (i = 0; i < gid_count; i++) {
				if (gids[i] == igid) {
					in_group = true;
					break;
				}
			}
		}
		bits = (mode >> (in_group ? 3 : 0)) & 7;
	}

	if ((mask & 4) && !(bits & 4))
		return -EACCES;
	if ((mask & 2) && !(bits & 2))
		return -EACCES;
	if ((mask & 1) && !(bits & 1))
		return -EACCES;
	return 0;
}

static int fnos_trim_load_ids(const struct fnos_trim_access *ta, kuid_t *uid,
			      bool *is_current, unsigned int *gid_count,
			      gid_t **gids)
{
	*gids = NULL;
	*gid_count = 0;
	if (ta->flags & FNOS_TA_CURRENT_USER) {
		*uid = current_fsuid();
		*is_current = true;
		return 0;
	}
	*is_current = false;
	if (!capable(CAP_SYS_ADMIN))
		return -EPERM;
	*uid = make_kuid(&init_user_ns, ta->uid);
	if (!uid_valid(*uid))
		return -EINVAL;
	if (ta->gid_count > 65536 || (ta->gid_count && !ta->gids))
		return -EINVAL;
	if (ta->gid_count) {
		gid_t *kbuf;

		kbuf = memdup_user(ta->gids, ta->gid_count * sizeof(gid_t));
		if (IS_ERR(kbuf))
			return PTR_ERR(kbuf);
		*gids = kbuf;
		*gid_count = ta->gid_count;
	}
	return 0;
}

static long fnos_trim_sys_faccessat(const char __user *arg, int mode, int flags)
{
	struct fnos_trim_access ta;
	struct path path;
	kuid_t uid;
	bool is_current;
	unsigned int gid_count;
	gid_t *gids;
	unsigned int lookup_flags = LOOKUP_FOLLOW;
	long res;

	if (mode & ~7)
		return -EINVAL;
	if (flags & ~(AT_EACCESS | AT_SYMLINK_NOFOLLOW | AT_EMPTY_PATH))
		return -EINVAL;
	if (copy_from_user(&ta, arg, sizeof(ta)))
		return -EFAULT;
	res = fnos_trim_load_ids(&ta, &uid, &is_current, &gid_count, &gids);
	if (res)
		return res;
	if (flags & AT_SYMLINK_NOFOLLOW)
		lookup_flags &= ~LOOKUP_FOLLOW;
	if (flags & AT_EMPTY_PATH)
		lookup_flags |= LOOKUP_EMPTY;
	res = user_path_at(AT_FDCWD, ta.filename, lookup_flags, &path);
	if (!res) {
		res = fnos_trim_perm_check(d_inode(path.dentry), mode, uid,
					   is_current, gid_count, gids);
		path_put(&path);
	}
	kfree(gids);
	return res;
}

static long fnos_trim_sys_get_perm(const char __user *arg)
{
	struct fnos_trim_access ta;
	struct path path;
	struct inode *inode;
	kuid_t uid;
	bool is_current;
	unsigned int gid_count;
	gid_t *gids;
	unsigned int perm = 0;
	long res;

	if (copy_from_user(&ta, arg, sizeof(ta)))
		return -EFAULT;
	res = fnos_trim_load_ids(&ta, &uid, &is_current, &gid_count, &gids);
	if (res)
		return res;
	res = user_path_at(AT_FDCWD, ta.filename, LOOKUP_FOLLOW, &path);
	if (res)
		goto out;
	inode = d_inode(path.dentry);
	if (!fnos_trim_perm_check(inode, 4, uid, is_current, gid_count, gids))
		perm |= 0x384;	/* read + read_attr/read_perm/read_ext_attr */
	/*
	 * write + append(0x8) + attr/owner/del (fnOS bits).  With append set
	 * an rwx directory yields 0x7fcf, matching the official 6.18 probe.
	 */
	if (!fnos_trim_perm_check(inode, 2, uid, is_current, gid_count, gids))
		perm |= 0x7c0a;
	if (!fnos_trim_perm_check(inode, 1, uid, is_current, gid_count, gids))
		perm |= 0x1;
	if (S_ISDIR(inode->i_mode))
		perm |= 0x40;	/* MAY_CHDIR */
	res = perm;
	path_put(&path);
out:
	kfree(gids);
	return res;
}

static long fnos_trim_sys_may_delete(const char __user *arg)
{
	struct fnos_trim_access ta;
	struct path path;
	struct dentry *parent;
	struct inode *dir;
	kuid_t uid;
	bool is_current;
	unsigned int gid_count;
	gid_t *gids;
	long res;

	if (copy_from_user(&ta, arg, sizeof(ta)))
		return -EFAULT;
	res = fnos_trim_load_ids(&ta, &uid, &is_current, &gid_count, &gids);
	if (res)
		return res;
	res = user_path_at(AT_FDCWD, ta.filename, LOOKUP_FOLLOW, &path);
	if (res)
		goto out;
	parent = dget_parent(path.dentry);
	dir = d_inode(parent);
	res = fnos_trim_perm_check(dir, 2 | 1, uid, is_current, gid_count, gids);
	if (!res && (dir->i_mode & S_ISVTX) && !uid_eq(uid, dir->i_uid) &&
	    !uid_eq(uid, d_inode(path.dentry)->i_uid))
		res = -EACCES;
	dput(parent);
	path_put(&path);
out:
	kfree(gids);
	return res;
}

static long fnos_trim_sys_get_posix_mode(const char __user *filename)
{
	struct path path;
	long res;

	res = user_path_at(AT_FDCWD, filename, LOOKUP_FOLLOW, &path);
	if (res)
		return res;
	res = d_inode(path.dentry)->i_mode;
	path_put(&path);
	return res;
}

static long fnos_trim_sys_realpath(const char __user *arg)
{
	struct fnos_trim_realpath rp;
	struct path path;
	char *page;
	char *p;
	long res;

	if (copy_from_user(&rp, arg, sizeof(rp)))
		return -EFAULT;
	res = user_path_at(AT_FDCWD, rp.filename, LOOKUP_FOLLOW, &path);
	if (res)
		return res;
	page = (char *)__get_free_page(GFP_KERNEL);
	if (!page) {
		path_put(&path);
		return -ENOMEM;
	}
	p = d_path(&path, page, PAGE_SIZE);
	path_put(&path);
	if (IS_ERR(p)) {
		res = PTR_ERR(p);
	} else {
		res = strlen(p) + 1;
		if (copy_to_user(rp.resolved, p, res))
			res = -EFAULT;
	}
	free_page((unsigned long)page);
	return res;
}

static long fnos_trim_sys_get_trimacl_xattr(const char __user *arg)
{
	struct fnos_trim_xattr_req rq;
	struct path path;
	struct dentry *dentry;
	struct inode *inode;
	struct fd f = { NULL, 0 };
	bool is_fd;
	char *kbuf = NULL;
	ssize_t len;
	long res;

	if (copy_from_user(&rq, arg, sizeof(rq)))
		return -EFAULT;
	is_fd = (rq.flags & FNOS_TRIM_XATTR_FLAG_FD) != 0;
	if (is_fd) {
		f = fdget(rq.fd);
		if (!f.file)
			return -EBADF;
		dentry = f.file->f_path.dentry;
		inode = d_inode(dentry);
	} else {
		res = user_path_at(AT_FDCWD, rq.filename, LOOKUP_FOLLOW, &path);
		if (res)
			return res;
		dentry = path.dentry;
		inode = d_inode(dentry);
	}
	if (rq.buffer_size) {
		kbuf = kvmalloc(rq.buffer_size, GFP_KERNEL);
		if (!kbuf) {
			res = -ENOMEM;
			goto out;
		}
	}
	len = __vfs_getxattr(dentry, inode, "system.trim_acl", kbuf,
			     rq.buffer_size);
	if (len > 0 && kbuf && copy_to_user(rq.buffer, kbuf, len))
		len = -EFAULT;
	res = len;
out:
	kvfree(kbuf);
	if (is_fd)
		fdput(f);
	else
		path_put(&path);
	return res;
}

static long fnos_trim_sys_is_trimacl(const char __user *filename)
{
	struct path path;
	struct dentry *root;
	char val[8];
	ssize_t n;
	long res;

	res = user_path_at(AT_FDCWD, filename, LOOKUP_FOLLOW, &path);
	if (res)
		return res;
	root = path.dentry->d_sb->s_root;
	n = __vfs_getxattr(root, d_inode(root), "user.is_trimacl",
			   val, sizeof(val) - 1);
	path_put(&path);
	if (n <= 0)
		return 0;
	val[n] = '\\0';
	return (val[0] == '1') ? 1 : 0;
}

static long fnos_trim_sys_set_ro_stat(const char __user *filename, int flags)
{
	if (!capable(CAP_SYS_ADMIN))
		return -EPERM;
	return 0;
}

static long fnos_trim_sys_set_ext_access(int mode)
{
	if (!capable(CAP_SYS_ADMIN))
		return -EPERM;
	fnos_ext_disk_access = (unsigned int)mode;
	return 0;
}

static long fnos_trim_sys_get_ext_access(void)
{
	return fnos_ext_disk_access;
}

static long fnos_trim_dispatch(int dfd, const char __user *filename, int mode,
			       int flags)
{
	switch (dfd) {
	case FNOS_TRIM_SYS_FACCESSAT:
		return fnos_trim_sys_faccessat(filename, mode, flags);
	case FNOS_TRIM_SYS_REALPATH:
		return fnos_trim_sys_realpath(filename);
	case FNOS_TRIM_SYS_SET_EXT_ACCESS:
		return fnos_trim_sys_set_ext_access(mode);
	case FNOS_TRIM_SYS_GET_EXT_ACCESS:
		return fnos_trim_sys_get_ext_access();
	case FNOS_TRIM_SYS_IS_TRIMACL:
		return fnos_trim_sys_is_trimacl(filename);
	case FNOS_TRIM_SYS_IS_MOUNTPOINT:
		return fnos_is_mountpoint(filename, flags);
	case FNOS_TRIM_SYS_SET_RO_STAT:
		return fnos_trim_sys_set_ro_stat(filename, flags);
	case FNOS_TRIM_SYS_GET_PERM:
		return fnos_trim_sys_get_perm(filename);
	case FNOS_TRIM_SYS_MAY_DELETE:
		return fnos_trim_sys_may_delete(filename);
	case FNOS_TRIM_SYS_GET_TRIMACL_XATTR:
		return fnos_trim_sys_get_trimacl_xattr(filename);
	case FNOS_TRIM_SYS_GET_POSIX_MODE:
		return fnos_trim_sys_get_posix_mode(filename);
	}
	return -EOPNOTSUPP;
}

"""


def patch_syscalls(root):
    p = root / "fs/open.c"
    s = p.read_text()
    s = replace_once(s, "#include <linux/mnt_idmapping.h>\n",
                     "#include <linux/mnt_idmapping.h>\n"
                     "#include <linux/xattr.h>\n", "open.c include")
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
    new = FNOS_TRIM_SHIM_C + """static long do_faccessat(int dfd, const char __user *filename, int mode, int flags)
{
\tstruct path path;
\tstruct inode *inode;
\tint res;
\tunsigned int lookup_flags = LOOKUP_FOLLOW;
\tconst struct cred *old_cred = NULL;

\tif (dfd >= FNOS_TRIM_SYS_FIRST && dfd <= FNOS_TRIM_SYS_LAST)
\t\treturn fnos_trim_dispatch(dfd, filename, mode, flags);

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