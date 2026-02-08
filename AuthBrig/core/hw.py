import subprocess
import re

def get_gpu_guids() -> list[str]:
    """
    Повертає список GUID відеокарт.
    Коректно обробляє AMD + NVIDIA, прибирає зайві рядки.
    """
    try:
        ps_script = r"Get-PnpDevice -Class Display | Select-Object -ExpandProperty InstanceId"
        output = subprocess.check_output(
            ["powershell", "-NoProfile", "-Command", ps_script],
            stderr=subprocess.STDOUT,
            shell=True
        ).decode("utf-8", errors="ignore")

        print("=== RAW GPU ENUM OUTPUT ===")
        print(output)
        print("============================")

        # ✅ Бере весь рядок повністю, навіть якщо 2+ сегменти після REV
        matches = re.findall(
            r"(PCI\\VEN_[0-9A-F]{4}&DEV_[0-9A-F]{4}.*)",
            output,
            flags=re.IGNORECASE
        )

        # ✅ фільтруємо зайве
        result = [
            m.strip()
            for m in matches
            if "\\" in m and len(m) > 20  # ніякого 'PCI'
        ]

        print("=== GPU GUID LIST (cleaned) ===")
        for r in result:
            print(r)
        print("================================")

        return result

    except Exception as e:
        print(f"[ERROR get_gpu_guids]: {e}")
        return []
