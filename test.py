import inspect
import os
import sys

# INFO-101: Tahlil qilinadigan kutubxonalar ro'yxati
# Quyidagi ro'yxatni tahlil qilish uchun xohlagan kutubxonangizni izohdan olib tashlashingiz mumkin.
LIBRARIES_TO_ANALYZE = [
    # "aiogram",
    # "sqlalchemy",
    # "MySQLdb",
    # "aiomysql",
    # "alembic",
    # "yt_dlp",
    # "ffmpeg",
    # "dotenv",
    # "pydantic",
    # "pydantic_settings",
    # "loguru",
    # "rich",
    # "aiohttp",
    "PIL",
]


def analyze_module(module, file, indent=""):
    """
    Kutubxona yoki modul tarkibini rekursiv tahlil qiladi va chiqaradi.
    """
    for name, obj in inspect.getmembers(module):
        if name.startswith("_"):
            continue

        if inspect.isfunction(obj):
            line = f"{indent}  - 📝 Funksiya: {name}{inspect.signature(obj)}\n"
            print(line, end="")
            file.write(line)
        elif inspect.isclass(obj):
            line = f"{indent}  - 📦 Klass: {name}\n"
            print(line, end="")
            file.write(line)

            # UPD-101: Klassning metodlarini ham terminalga chiqarish
            for method_name, method_obj in inspect.getmembers(obj, predicate=inspect.isfunction):
                if not method_name.startswith("_"):
                    method_line = (
                        f"{indent}    - ⚙️ Metod: {method_name}{inspect.signature(method_obj)}\n"
                    )
                    print(method_line, end="")
                    file.write(method_line)
        elif inspect.ismodule(obj):
            line = f"{indent}  - 📁 Modul: {name}\n"
            print(line, end="")
            file.write(line)
            if hasattr(obj, "__path__") and os.path.dirname(obj.__path__[0]) == os.path.dirname(
                module.__path__[0]
            ):
                analyze_module(obj, file, indent + "  ")
        else:
            # INFO-103: Qo'shimcha atributlarni ham ko'rsatish
            line = f"{indent}  - 📜 Atribut: {name} ({type(obj).__name__})\n"
            print(line, end="")
            file.write(line)
            pass


def main():
    """
    Asosiy funksiya: belgilangan kutubxonalarni yuklab, tahlil qiladi va faylga yozadi.
    """
    output_dir = "analysis_reports"
    if not os.path.exists(output_dir):
        os.makedirs(output_dir)

    for lib_name in LIBRARIES_TO_ANALYZE:
        file_name = os.path.join(output_dir, f"{lib_name}_analysis.txt")

        # INFO-104: Har bir tahlil boshlanganda terminalga xabar chiqarish
        print("\n==========================================")
        print(f"📊 {lib_name} ({sys.version}) kutubxonasini tahlil qilish")
        print("==========================================")

        with open(file_name, "w", encoding="utf-8") as f:
            f.write("==========================================\n")
            f.write(f"📊 {lib_name} ({sys.version}) kutubxonasini tahlil qilish\n")
            f.write("==========================================\n")

            try:
                lib = __import__(lib_name)
                analyze_module(lib, f)
                print(
                    f"✅ {lib_name} kutubxonasi muvaffaqiyatli tahlil qilindi. Ma'lumotlar '{file_name}' fayliga yozildi."
                )
            except ImportError:
                f.write(
                    f"🚫 Xatolik: '{lib_name}' kutubxonasi topilmadi. O'rnatilganligiga ishonch hosil qiling.\n"
                )
                print(f"🚫 Xatolik: '{lib_name}' kutubxonasi topilmadi.")
            except Exception as e:
                f.write(f"🚫 Xatolik: {lib_name} tahlilida kutilmagan xato yuz berdi: {e}\n")
                print(f"🚫 Xatolik: {lib_name} tahlilida kutilmagan xato yuz berdi: {e}")


if __name__ == "__main__":
    main()
