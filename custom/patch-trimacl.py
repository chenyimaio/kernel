#!/usr/bin/env python3
"""Patch fnOS's custom `trimacl` mount option into ext4 and btrfs.

fnOS storage manager mounts volumes with `-o trimacl` (ext4 also adds
`prjquota`).  Upstream Rockchip Linux 6.1 does not know `trimacl` and rejects
the mount with EINVAL.  Accept the flag as a no-op so fnOS volume mounts work;
project quotas themselves are stock kernel functionality and already enabled.
"""
import pathlib
import sys


def replace_once(s, old, new, what):
    n = s.count(old)
    if n != 1:
        raise SystemExit("patching %s: expected 1 occurrence of %r, found %d" % (what, old, n))
    return s.replace(old, new, 1)


def main():
    if len(sys.argv) != 2:
        raise SystemExit("usage: patch-trimacl.py <kernel-src>")
    root = pathlib.Path(sys.argv[1])

    p = root / "fs/ext4/super.c"
    s = p.read_text()
    s = replace_once(
        s,
        "\tOpt_usrquota, Opt_grpquota, Opt_prjquota,\n",
        "\tOpt_usrquota, Opt_grpquota, Opt_prjquota, Opt_trimacl,\n",
        "ext4 enum",
    )
    s = replace_once(
        s,
        '\tfsparam_flag\t("prjquota",\t\tOpt_prjquota),\n',
        '\tfsparam_flag\t("prjquota",\t\tOpt_prjquota),\n'
        '\tfsparam_flag\t("trimacl",\t\tOpt_trimacl),\n',
        "ext4 param spec",
    )
    s = replace_once(
        s,
        "\t{Opt_prjquota, EXT4_MOUNT_QUOTA | EXT4_MOUNT_PRJQUOTA,\n"
        "\t\t\t\t\t\t\tMOPT_SET | MOPT_Q},\n",
        "\t{Opt_prjquota, EXT4_MOUNT_QUOTA | EXT4_MOUNT_PRJQUOTA,\n"
        "\t\t\t\t\t\t\tMOPT_SET | MOPT_Q},\n"
        "\t{Opt_trimacl, 0, 0},\n",
        "ext4 mount_opts",
    )
    s = replace_once(
        s,
        "\tcase Opt_removed:\n"
        "\t\text4_msg(NULL, KERN_WARNING, \"Ignoring removed %s option\",\n"
        "\t\t\t param->key);\n"
        "\t\treturn 0;\n",
        "\tcase Opt_trimacl:\n"
        "\t\t/* fnOS per-volume ACL flag: accepted as a no-op by vanilla 6.1 */\n"
        "\t\treturn 0;\n"
        "\tcase Opt_removed:\n"
        "\t\text4_msg(NULL, KERN_WARNING, \"Ignoring removed %s option\",\n"
        "\t\t\t param->key);\n"
        "\t\treturn 0;\n",
        "ext4 switch",
    )
    p.write_text(s)

    p = root / "fs/btrfs/super.c"
    s = p.read_text()
    s = replace_once(
        s,
        "\tOpt_thread_pool,\n",
        "\tOpt_thread_pool,\n\tOpt_trimacl,\n",
        "btrfs enum",
    )
    s = replace_once(
        s,
        '\t{Opt_thread_pool, "thread_pool=%u"},\n',
        '\t{Opt_thread_pool, "thread_pool=%u"},\n'
        '\t{Opt_trimacl, "trimacl"},\n',
        "btrfs tokens",
    )
    s = replace_once(
        s,
        "\t\tcase Opt_subvol:\n"
        "\t\tcase Opt_subvol_empty:\n"
        "\t\tcase Opt_subvolid:\n"
        "\t\tcase Opt_device:\n",
        "\t\tcase Opt_trimacl:\n"
        "\t\t\t/* fnOS per-volume ACL flag: accepted as a no-op by vanilla 6.1 */\n"
        "\t\t\tbreak;\n"
        "\t\tcase Opt_subvol:\n"
        "\t\tcase Opt_subvol_empty:\n"
        "\t\tcase Opt_subvolid:\n"
        "\t\tcase Opt_device:\n",
        "btrfs switch",
    )
    p.write_text(s)
    print("trimacl patch applied to ext4 and btrfs")


if __name__ == "__main__":
    main()
