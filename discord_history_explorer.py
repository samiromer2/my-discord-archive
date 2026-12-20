#!/usr/bin/env python3
"""
Discord Data Export Viewer
Reads a Discord data export ZIP locally. No network, database, or third-party packages.
Run: python3 discord_history_explorer.py
"""
import json, zipfile, tkinter as tk
from tkinter import ttk, filedialog, messagebox
from pathlib import Path

APP_TITLE = "Discord Data Export Viewer"

class DiscordExplorer:
    def __init__(self, root):
        self.root = root
        self.root.title(APP_TITLE)
        self.root.geometry("1180x760")
        self.root.minsize(850, 540)
        self.zip_path = None
        self.archive = None
        self.conversations = []
        self.visible = []
        self.current = None
        self.search_after = None
        self._build()
        self.root.after(250, self.choose_initial_file)

    def _build(self):
        style = ttk.Style()
        try: style.theme_use("clam")
        except tk.TclError: pass
        style.configure("Header.TLabel", font=("Helvetica", 16, "bold"))
        style.configure("Sub.TLabel", foreground="#666666")
        style.configure("Treeview", rowheight=28, font=("Helvetica", 10))
        style.configure("Treeview.Heading", font=("Helvetica", 10, "bold"))

        top = ttk.Frame(self.root, padding=(14, 12))
        top.pack(fill="x")
        ttk.Label(top, text="Discord Data Export Viewer", style="Header.TLabel").pack(side="left")
        ttk.Button(top, text="Open Discord ZIP…", command=self.open_zip).pack(side="right")
        self.file_label = ttk.Label(top, text="No export loaded", style="Sub.TLabel")
        self.file_label.pack(side="right", padx=14)

        body = ttk.Panedwindow(self.root, orient="horizontal")
        body.pack(fill="both", expand=True, padx=12, pady=(0, 12))

        left = ttk.Frame(body, padding=8)
        right = ttk.Frame(body, padding=8)
        body.add(left, weight=1)
        body.add(right, weight=4)

        ttk.Label(left, text="CONVERSATIONS", font=("Helvetica", 10, "bold")).pack(anchor="w")
        self.search_var = tk.StringVar()
        search = ttk.Entry(left, textvariable=self.search_var)
        search.pack(fill="x", pady=(8, 5))
        search.insert(0, "")
        self.search_var.trace_add("write", lambda *_: self.filter_conversations())
        ttk.Label(left, text="Search people, servers, channels or messages", style="Sub.TLabel",
                  wraplength=270).pack(anchor="w", pady=(0, 8))
        list_frame = ttk.Frame(left)
        list_frame.pack(fill="both", expand=True)
        self.listbox = tk.Listbox(list_frame, activestyle="dotbox", font=("Helvetica", 10),
                                  borderwidth=0, highlightthickness=0, exportselection=False)
        sb = ttk.Scrollbar(list_frame, orient="vertical", command=self.listbox.yview)
        self.listbox.configure(yscrollcommand=sb.set)
        self.listbox.pack(side="left", fill="both", expand=True)
        sb.pack(side="right", fill="y")
        self.listbox.bind("<<ListboxSelect>>", self.select_conversation)

        header = ttk.Frame(right)
        header.pack(fill="x", pady=(0, 8))
        self.convo_title = ttk.Label(header, text="Choose a conversation", style="Header.TLabel")
        self.convo_title.pack(anchor="w")
        self.convo_subtitle = ttk.Label(header, text="Your messages will appear here.", style="Sub.TLabel")
        self.convo_subtitle.pack(anchor="w", pady=(3, 0))

        msgwrap = ttk.Frame(right)
        msgwrap.pack(fill="both", expand=True)
        self.messages = tk.Text(msgwrap, wrap="word", font=("Helvetica", 11), padx=14, pady=12,
                                spacing1=3, spacing3=9, state="disabled", relief="flat",
                                background="#fbfbfc", foreground="#202124")
        msb = ttk.Scrollbar(msgwrap, orient="vertical", command=self.messages.yview)
        self.messages.configure(yscrollcommand=msb.set)
        self.messages.pack(side="left", fill="both", expand=True)
        msb.pack(side="right", fill="y")
        self.messages.tag_configure("date", foreground="#777777", font=("Helvetica", 9))
        self.messages.tag_configure("body", foreground="#202124", font=("Helvetica", 11))
        self.messages.tag_configure("attachment", foreground="#315f9b", font=("Helvetica", 10, "italic"))

        bottom = ttk.Frame(right)
        bottom.pack(fill="x", pady=(8, 0))
        self.status = ttk.Label(bottom, text="Open your Discord export ZIP to begin.", style="Sub.TLabel")
        self.status.pack(side="left")
        ttk.Button(bottom, text="Export this conversation as HTML…",
                   command=self.export_html).pack(side="right")

    def choose_initial_file(self):
        # The uploaded archive may be selected automatically if it is in the usual download location.
        candidates = [Path("/mnt/data/Archive.zip"), Path.home() / "Downloads" / "Archive.zip"]
        for p in candidates:
            if p.exists():
                self.load_zip(str(p))
                return

    def open_zip(self):
        path = filedialog.askopenfilename(title="Choose your Discord data export",
            filetypes=[("ZIP archives", "*.zip"), ("All files", "*")])
        if path: self.load_zip(path)

    def read_json(self, name, default):
        try: return json.loads(self.archive.read(name).decode("utf-8-sig"))
        except Exception: return default

    def load_zip(self, path):
        try:
            newzip = zipfile.ZipFile(path)
            names = set(newzip.namelist())
            if "Messages/index.json" not in names:
                raise ValueError("I couldn't find Messages/index.json. Please choose the original Discord export ZIP.")
            self.archive = newzip
            self.zip_path = path
            message_index = self.read_json("Messages/index.json", {})
            server_index = self.read_json("Servers/index.json", {})
            self.conversations = []
            for cid, label in message_index.items():
                base = f"Messages/{cid}/"
                channel = self.read_json(base + "channel.json", {})
                msgs = self.read_json(base + "messages.json", [])
                if not isinstance(msgs, list): msgs = []
                typ = channel.get("type", "UNKNOWN")
                if typ == "DM":
                    kind = "DIRECT MESSAGE"
                elif typ == "GROUP_DM":
                    kind = "GROUP DM"
                else:
                    kind = "SERVER"
                # Export index labels may say "Unknown channel, <server name>".
                display = str(label)
                server_name = ""
                if typ in ("GUILD_TEXT", "PUBLIC_THREAD"):
                    for sid, sname in server_index.items():
                        if display == sname or display.endswith(", " + sname):
                            server_name = sname
                            break
                    if not server_name and display.startswith("Unknown channel, "):
                        server_name = display[len("Unknown channel, "):]
                self.conversations.append({
                    "id": str(cid), "label": display, "kind": kind,
                    "server": server_name, "channel": channel, "messages": msgs
                })
            self.conversations.sort(key=lambda c: (0 if c["kind"] == "DIRECT MESSAGE" else 1,
                                                    c["label"].casefold()))
            self.file_label.config(text=Path(path).name)
            self.filter_conversations()
            total = sum(len(c["messages"]) for c in self.conversations)
            dms = sum(c["kind"] == "DIRECT MESSAGE" for c in self.conversations)
            servers = len(server_index)
            self.status.config(text=f"{len(self.conversations):,} conversations/channels  •  {total:,} messages  •  {dms:,} DMs  •  {servers:,} servers in server index")
        except Exception as e:
            messagebox.showerror("Could not open export", str(e))

    def filter_conversations(self):
        q = self.search_var.get().strip().casefold()
        self.visible = []
        for c in self.conversations:
            if not q or q in c["label"].casefold() or q in c["kind"].casefold() or q in c["server"].casefold():
                self.visible.append(c)
                continue
            # Include a conversation if any message matches the search.
            if any(q in str(m.get("Contents", "")).casefold() for m in c["messages"]):
                self.visible.append(c)
        self.listbox.delete(0, "end")
        for c in self.visible:
            prefix = "✉  " if c["kind"] == "DIRECT MESSAGE" else ("👥  " if c["kind"] == "GROUP DM" else "▣  ")
            label = c["label"]
            self.listbox.insert("end", prefix + label)
        if self.current and self.current not in self.visible:
            self.current = None
            self.show_messages(None)
        self.status.config(text=f"Showing {len(self.visible):,} of {len(self.conversations):,} conversations")

    def select_conversation(self, _event=None):
        sel = self.listbox.curselection()
        if not sel: return
        c = self.visible[sel[0]]
        self.current = c
        self.show_messages(c)

    def show_messages(self, c):
        self.messages.configure(state="normal")
        self.messages.delete("1.0", "end")
        if not c:
            self.convo_title.config(text="Choose a conversation")
            self.convo_subtitle.config(text="Search by server, person, channel or message.")
            self.messages.configure(state="disabled")
            return
        self.convo_title.config(text=c["label"])
        self.convo_subtitle.config(text=f'{c["kind"]}  •  {len(c["messages"]):,} messages')
        msgs = c["messages"]
        # Export format usually lists newest first; show oldest first for natural reading.
        try:
            msgs = sorted(msgs, key=lambda m: str(m.get("Timestamp", "")))
        except Exception: pass
        for m in msgs:
            stamp = str(m.get("Timestamp", "Date not provided"))
            content = str(m.get("Contents", "") or "")
            attachment = str(m.get("Attachments", "") or "")
            self.messages.insert("end", stamp + "\n", "date")
            self.messages.insert("end", (content if content else "[No text content]") + "\n", "body")
            if attachment:
                self.messages.insert("end", "Attachment: " + attachment + "\n", "attachment")
            self.messages.insert("end", "\n")
        self.messages.configure(state="disabled")
        self.messages.yview_moveto(1.0)

    def export_html(self):
        c = self.current
        if not c:
            messagebox.showinfo("Choose a conversation", "Select a conversation first.")
            return
        path = filedialog.asksaveasfilename(title="Export conversation",
            defaultextension=".html", initialfile="discord-conversation.html",
            filetypes=[("HTML file", "*.html")])
        if not path: return
        import html
        msgs = sorted(c["messages"], key=lambda m: str(m.get("Timestamp", "")))
        chunks = ["<!doctype html><html><head><meta charset='utf-8'><title>Discord conversation</title>",
                  "<style>body{font:15px system-ui;max-width:900px;margin:40px auto;padding:0 20px;color:#222}article{padding:12px 16px;margin:12px 0;background:#f4f5f7;border-radius:10px}.date{color:#777;font-size:12px}.content{white-space:pre-wrap;overflow-wrap:anywhere}</style></head><body>",
                  f"<h1>{html.escape(c['label'])}</h1>", f"<p>{len(msgs)} messages · {html.escape(c['kind'])}</p>"]
        for m in msgs:
            chunks.append("<article><div class='date'>" + html.escape(str(m.get("Timestamp",""))) +
                          "</div><div class='content'>" + html.escape(str(m.get("Contents","") or "[No text content]")) + "</div>")
            if m.get("Attachments"):
                chunks.append("<p>Attachment: " + html.escape(str(m["Attachments"])) + "</p>")
            chunks.append("</article>")
        chunks.append("</body></html>")
        Path(path).write_text("\n".join(chunks), encoding="utf-8")
        messagebox.showinfo("Export complete", f"Saved conversation to:\n{path}")

if __name__ == "__main__":
    root = tk.Tk()
    DiscordExplorer(root)
    root.mainloop()
