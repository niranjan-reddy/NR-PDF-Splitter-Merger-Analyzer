import ctypes
import os
import subprocess

MB_YESNO = 0x00000004
MB_YESNOCANCEL = 0x00000003
MB_ICONWARNING = 0x00000030
MB_TOPMOST = 0x00040000
IDYES = 6
IDCANCEL = 2


def main():
    message = (
        "WARNING: This will remove NR PDF Workshop from this computer.\n\n"
        "Choose an option:\n"
        "  Yes = uninstall the software AND remove signing history and generated PDF output\n"
        "  No = uninstall the software but keep signing history and generated PDF output\n"
        "  Cancel = do nothing"
    )
    result = ctypes.windll.user32.MessageBoxW(
        None,
        message,
        "Uninstall NR PDF Workshop",
        MB_YESNOCANCEL | MB_ICONWARNING | MB_TOPMOST,
    )

    if result == IDCANCEL:
        return

    remove_user_data = result == IDYES
    app_dir = os.path.dirname(os.path.abspath(__file__))
    uninstaller = os.path.join(app_dir, "unins000.exe")
    if not os.path.isfile(uninstaller):
        ctypes.windll.user32.MessageBoxW(
            None,
            "The standard uninstaller could not be found. Run Windows Settings > Apps to uninstall NR PDF Workshop.",
            "Uninstallation unavailable",
            MB_YESNO | MB_ICONWARNING | MB_TOPMOST,
        )
        return

    argument = "/REMOVEUSERDATA=1" if remove_user_data else "/REMOVEUSERDATA=0"
    subprocess.Popen([uninstaller, argument], cwd=app_dir)


if __name__ == "__main__":
    main()
