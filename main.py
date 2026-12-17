import tkinter as tk
from tkinter import ttk
import sqlite3
import shlex
from datetime import datetime

APP_TITLE = "SERVER SIMULATOR v0.1"
DB_FILE = "server_simulator.db"

HOME_CAPACITY = {"cpu": 16, "ram": 128, "disk": 4000}
STARTING_MONEY = 5000.0

class Game:
    def __init__(self):
        self.db = sqlite3.connect(DB_FILE)
        self.db.row_factory = sqlite3.Row
        self.db.execute("""
            CREATE TABLE IF NOT EXISTS servers (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                name TEXT UNIQUE NOT NULL,
                os TEXT NOT NULL,
                cpu INTEGER NOT NULL,
                ram INTEGER NOT NULL,
                disk INTEGER NOT NULL,
                status TEXT NOT NULL DEFAULT 'STOPPED',
                created_at TEXT NOT NULL
            )
        """)
        self.db.execute("""
            CREATE TABLE IF NOT EXISTS state (
                key TEXT PRIMARY KEY,
                value TEXT NOT NULL
            )
        """)
        self.db.commit()
        self._set_default("money", str(STARTING_MONEY))
        self._set_default("game_minutes", "0")
        self.db.commit()

    def _set_default(self, key, value):
        self.db.execute("INSERT OR IGNORE INTO state(key,value) VALUES(?,?)", (key, value))

    def get_state(self, key):
        row = self.db.execute("SELECT value FROM state WHERE key=?", (key,)).fetchone()
        return row["value"] if row else None

    def set_state(self, key, value):
        self.db.execute(
            "INSERT INTO state(key,value) VALUES(?,?) "
            "ON CONFLICT(key) DO UPDATE SET value=excluded.value",
            (key, str(value))
        )
        self.db.commit()

    @property
    def money(self):
        return float(self.get_state("money"))

    @property
    def servers(self):
        return self.db.execute("SELECT * FROM servers ORDER BY id").fetchall()

    def used_resources(self):
        rows = self.db.execute("SELECT cpu,ram,disk FROM servers").fetchall()
        return {
            "cpu": sum(r["cpu"] for r in rows),
            "ram": sum(r["ram"] for r in rows),
            "disk": sum(r["disk"] for r in rows),
        }

    def create_server(self, name, os_name, cpu, ram, disk):
        if not name or any(c.isspace() for c in name):
            raise ValueError("Server nomi bo'sh bo'lmasin va probel ishlatilmasin.")
        if cpu < 1 or ram < 1 or disk < 1:
            raise ValueError("CPU, RAM va disk kamida 1 bo'lishi kerak.")
        used = self.used_resources()
        for key, value in (("cpu", cpu), ("ram", ram), ("disk", disk)):
            if used[key] + value > HOME_CAPACITY[key]:
                raise ValueError(f"{key.upper()} yetarli emas. Bo'sh: {HOME_CAPACITY[key] - used[key]}")
        try:
            self.db.execute(
                "INSERT INTO servers(name,os,cpu,ram,disk,status,created_at) "
                "VALUES(?,?,?,?,?,'STOPPED',?)",
                (name, os_name, cpu, ram, disk, datetime.now().isoformat(timespec="minutes"))
            )
            self.db.commit()
        except sqlite3.IntegrityError:
            raise ValueError("Bu nomdagi server allaqachon mavjud.")

    def set_server_status(self, name, status):
        row = self.db.execute("SELECT * FROM servers WHERE name=?", (name,)).fetchone()
        if not row:
            raise ValueError(f"Server topilmadi: {name}")
        self.db.execute("UPDATE servers SET status=? WHERE name=?", (status, name))
        self.db.commit()

    def delete_server(self, name):
        cur = self.db.execute("DELETE FROM servers WHERE name=?", (name,))
        self.db.commit()
        if cur.rowcount == 0:
            raise ValueError(f"Server topilmadi: {name}")

    def close(self):
        self.db.close()


class SimulatorApp:
    def __init__(self, root):
        self.root = root
        self.root.title(APP_TITLE)
        self.root.geometry("980x650")
        self.root.minsize(760, 520)
        self.root.configure(bg="#10151c")
        self.game = Game()

        self._build_ui()
        self.write_line("SERVER SIMULATOR v0.1")
        self.write_line("Virtual infrastructure environment initialized.")
        self.write_line("Type 'help' to see available commands.")
        self.write_line("")
        self.prompt()
        self.refresh_status()
        self.entry.focus_set()
        self.root.protocol("WM_DELETE_WINDOW", self.on_close)

    def _build_ui(self):
        style = ttk.Style()
        style.theme_use("clam")
        style.configure("Treeview", background="#151d27", foreground="#dce6f2",
                        fieldbackground="#151d27", rowheight=27, borderwidth=0)
        style.configure("Treeview.Heading", background="#202b38", foreground="#9bd3f5",
                        font=("Arial", 10, "bold"))
        style.map("Treeview", background=[("selected", "#24506a")])

        header = tk.Frame(self.root, bg="#182330", height=58)
        header.pack(fill="x")
        tk.Label(header, text="◈  SERVER SIMULATOR", bg="#182330", fg="#d9efff",
                 font=("Arial", 16, "bold")).pack(side="left", padx=18, pady=14)
        self.header_status = tk.Label(header, text="● HOME SERVER ONLINE",
                                      bg="#182330", fg="#63d6a0", font=("Arial", 10, "bold"))
        self.header_status.pack(side="right", padx=18)

        body = tk.Frame(self.root, bg="#10151c")
        body.pack(fill="both", expand=True, padx=14, pady=14)

        left = tk.Frame(body, bg="#10151c")
        left.pack(side="left", fill="both", expand=True)

        right = tk.Frame(body, bg="#182330", width=270)
        right.pack(side="right", fill="y", padx=(12, 0))
        right.pack_propagate(False)

        tk.Label(left, text="SYSTEM TERMINAL", bg="#10151c", fg="#8dbbd8",
                 font=("Arial", 10, "bold")).pack(anchor="w", pady=(0, 7))

        terminal_frame = tk.Frame(left, bg="#080c11", highlightbackground="#263747",
                                  highlightthickness=1)
        terminal_frame.pack(fill="both", expand=True)
        self.output = tk.Text(terminal_frame, bg="#080c11", fg="#c7d6e5",
                              insertbackground="#ffffff", font=("DejaVu Sans Mono", 10),
                              wrap="word", bd=0, padx=12, pady=12, state="disabled")
        scrollbar = ttk.Scrollbar(terminal_frame, command=self.output.yview)
        self.output.configure(yscrollcommand=scrollbar.set)
        self.output.pack(side="left", fill="both", expand=True)
        scrollbar.pack(side="right", fill="y")
        self.output.tag_configure("prompt", foreground="#73c7ff")
        self.output.tag_configure("good", foreground="#63d6a0")
        self.output.tag_configure("error", foreground="#ff7777")
        self.output.tag_configure("muted", foreground="#8393a3")

        input_row = tk.Frame(left, bg="#10151c")
        input_row.pack(fill="x", pady=(9, 0))
        tk.Label(input_row, text="root@home-server:~#", bg="#10151c", fg="#73c7ff",
                 font=("DejaVu Sans Mono", 10, "bold")).pack(side="left", padx=(0, 8))
        self.entry = tk.Entry(input_row, bg="#182330", fg="#e7f0f8",
                              insertbackground="white", relief="flat",
                              font=("DejaVu Sans Mono", 10))
        self.entry.pack(side="left", fill="x", expand=True, ipady=9)
        self.entry.bind("<Return>", self.execute_command)

        tk.Label(right, text="HOME SERVER", bg="#182330", fg="#9bd3f5",
                 font=("Arial", 12, "bold")).pack(anchor="w", padx=14, pady=(16, 12))
        self.stat_labels = {}
        for key, title, unit in [
            ("cpu", "CPU CORES", "cores"),
            ("ram", "MEMORY", "GB"),
            ("disk", "STORAGE", "GB"),
        ]:
            card = tk.Frame(right, bg="#202d3b")
            card.pack(fill="x", padx=12, pady=5)
            tk.Label(card, text=title, bg="#202d3b", fg="#9aabba",
                     font=("Arial", 8, "bold")).pack(anchor="w", padx=10, pady=(8, 0))
            label = tk.Label(card, text="", bg="#202d3b", fg="#f0f6fb",
                             font=("Arial", 14, "bold"))
            label.pack(anchor="w", padx=10, pady=(2, 8))
            self.stat_labels[key] = label

        self.money_label = tk.Label(right, text="", bg="#182330", fg="#63d6a0",
                                    font=("Arial", 13, "bold"))
        self.money_label.pack(anchor="w", padx=14, pady=(15, 5))
        self.server_count_label = tk.Label(right, text="", bg="#182330", fg="#a9b8c7",
                                           font=("Arial", 9))
        self.server_count_label.pack(anchor="w", padx=14)

        tk.Label(right, text="QUICK COMMANDS", bg="#182330", fg="#9bd3f5",
                 font=("Arial", 9, "bold")).pack(anchor="w", padx=14, pady=(25, 8))
        for cmd in ("help", "status", "server list", "finance"):
            b = tk.Button(right, text=cmd, anchor="w", command=lambda c=cmd: self.run_quick(c),
                          bg="#263849", fg="#e1edf7", activebackground="#34536c",
                          activeforeground="white", relief="flat", bd=0,
                          font=("DejaVu Sans Mono", 9), padx=10, pady=7)
            b.pack(fill="x", padx=12, pady=2)

    def write_line(self, text, tag=None):
        self.output.configure(state="normal")
        self.output.insert("end", text + "\n", tag or "")
        self.output.see("end")
        self.output.configure(state="disabled")

    def prompt(self):
        self.write_line("root@home-server:~#", "prompt")

    def run_quick(self, command):
        self.entry.delete(0, "end")
        self.entry.insert(0, command)
        self.execute_command()

    def refresh_status(self):
        used = self.game.used_resources()
        for key in ("cpu", "ram", "disk"):
            free = HOME_CAPACITY[key] - used[key]
            unit = "GB" if key != "cpu" else "cores"
            self.stat_labels[key].config(
                text=f"{used[key]} / {HOME_CAPACITY[key]} {unit} used"
            )
        self.money_label.config(text=f"${self.game.money:,.2f}")
        self.server_count_label.config(text=f"Virtual servers: {len(self.game.servers)}")
        self.root.after(1000, self.refresh_status)

    def execute_command(self, event=None):
        command = self.entry.get().strip()
        self.entry.delete(0, "end")
        if not command:
            return
        self.write_line(f"root@home-server:~# {command}", "prompt")
        try:
            args = shlex.split(command)
            self.handle_command(args)
        except ValueError as exc:
            self.write_line(f"ERROR: {exc}", "error")
        except Exception as exc:
            self.write_line(f"INTERNAL ERROR: {exc}", "error")
        self.write_line("")
        self.prompt()
        self.refresh_status()

    def handle_command(self, args):
        cmd = args[0].lower()

        if cmd in ("help", "?"):
            self.write_line("AVAILABLE COMMANDS", "good")
            for line in [
                "  help                         Show this help",
                "  status                       Show Home Server status",
                "  server list                  List virtual servers",
                "  server create NAME --cpu N --ram N --disk N [--os Ubuntu]",
                "  server start NAME            Start a virtual server",
                "  server stop NAME             Stop a virtual server",
                "  server delete NAME           Delete a virtual server",
                "  finance                      Show current balance",
                "  clear                        Clear terminal",
                "  exit                         Close the simulator",
            ]:
                self.write_line(line)
            self.write_line("Tip: values are simulated; no real system commands are executed.", "muted")

        elif cmd == "clear":
            self.output.configure(state="normal")
            self.output.delete("1.0", "end")
            self.output.configure(state="disabled")

        elif cmd == "exit":
            self.on_close()

        elif cmd == "status":
            used = self.game.used_resources()
            self.write_line("HOME SERVER STATUS", "good")
            self.write_line("System: ONLINE")
            self.write_line(f"CPU:    {used['cpu']} / {HOME_CAPACITY['cpu']} cores allocated")
            self.write_line(f"RAM:    {used['ram']} / {HOME_CAPACITY['ram']} GB allocated")
            self.write_line(f"DISK:   {used['disk']} / {HOME_CAPACITY['disk']} GB allocated")
            self.write_line(f"Balance: ${self.game.money:,.2f}")

        elif cmd == "finance":
            self.write_line(f"Available balance: ${self.game.money:,.2f}", "good")
            self.write_line("Operating expenses and customer income will arrive in a later version.", "muted")

        elif cmd == "server":
            if len(args) < 2:
                raise ValueError("Usage: server list | create | start | stop | delete")
            action = args[1].lower()
            if action == "list":
                rows = self.game.servers
                if not rows:
                    self.write_line("No virtual servers found. Create one with 'server create'.", "muted")
                else:
                    self.write_line("ID  NAME          OS                 CPU   RAM   DISK   STATUS", "good")
                    for r in rows:
                        self.write_line(
                            f"{r['id']:<3} {r['name']:<13} {r['os']:<18} "
                            f"{r['cpu']:<5} {r['ram']:<5} {r['disk']:<6} {r['status']}"
                        )
            elif action == "create":
                self.create_from_args(args[2:])
            elif action in ("start", "stop", "delete"):
                if len(args) != 3:
                    raise ValueError(f"Usage: server {action} NAME")
                name = args[2]
                if action == "start":
                    self.game.set_server_status(name, "ONLINE")
                    self.write_line(f"{name}: server is now ONLINE.", "good")
                elif action == "stop":
                    self.game.set_server_status(name, "STOPPED")
                    self.write_line(f"{name}: server is now STOPPED.", "good")
                else:
                    self.game.delete_server(name)
                    self.write_line(f"{name}: server deleted.", "good")
            else:
                raise ValueError(f"Unknown server action: {action}")
        else:
            self.write_line(f"Command not found: {cmd}. Type 'help'.", "error")

    def create_from_args(self, tokens):
        if not tokens:
            raise ValueError("Usage: server create NAME --cpu N --ram N --disk N [--os Ubuntu]")
        name = tokens[0]
        options = {"--cpu": None, "--ram": None, "--disk": None, "--os": "Ubuntu Server 24.04"}
        i = 1
        while i < len(tokens):
            key = tokens[i]
            if key not in options or i + 1 >= len(tokens):
                raise ValueError(f"Invalid option: {key}")
            options[key] = tokens[i + 1]
            i += 2
        for key in ("--cpu", "--ram", "--disk"):
            if options[key] is None:
                raise ValueError(f"Missing required option: {key}")
        cpu, ram, disk = int(options["--cpu"]), int(options["--ram"]), int(options["--disk"])
        self.game.create_server(name, options["--os"], cpu, ram, disk)
        self.write_line(f"Server '{name}' created successfully.", "good")
        self.write_line(f"OS: {options['--os']} | CPU: {cpu} | RAM: {ram} GB | Disk: {disk} GB")

    def on_close(self):
        self.game.close()
        self.root.destroy()


if __name__ == "__main__":
    root = tk.Tk()
    app = SimulatorApp(root)
    root.mainloop()
