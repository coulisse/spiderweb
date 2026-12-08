import os, shutil

def _copy_if_missing(src, dst):
    if not os.path.exists(dst):
        shutil.copy2(src, dst)

def copy_missing(src, dst):
    """Copy the files of src into dst, never overwriting the existing ones."""
    shutil.copytree(src, dst, dirs_exist_ok=True,
                    ignore=shutil.ignore_patterns('.gitignore'),
                    copy_function=_copy_if_missing)

def is_local_path(target):
    """True if target is a path of this site, safe to redirect to."""
    # browsers read "\\" as "/" and drop tabs and newlines, so "/\\host" leaves the site
    return (bool(target) and target.startswith("/") and not target.startswith("//")
            and "\\" not in target and target.isprintable())

def check_create_path(path):
    if not os.path.exists(path):
        print(f"path {path} not found")
        try:
            os.makedirs(path)
        except Exception as e:
            print("Error creating path")
            print(e)
            raise
        return 1
    else:
        return 0
