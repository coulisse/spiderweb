import os, shutil

def _copy_if_missing(src, dst):
    if not os.path.exists(dst):
        shutil.copy2(src, dst)

def copy_missing(src, dst):
    """Copy the files of src into dst, never overwriting the existing ones."""
    shutil.copytree(src, dst, dirs_exist_ok=True,
                    ignore=shutil.ignore_patterns('.gitignore'),
                    copy_function=_copy_if_missing)

def check_create_path(path):
    if not os.path.exists(path):
        print(f"path %s not found",path)
        try:
            os.makedirs(path)
        except Exception as e:
            print("Error creating path")
            print(e)
            raise
        finally:
            return 1
    else:
        return 0
