# Discord Data Export Viewer

A local viewer for a Discord data export. After you download your Discord data package, this app opens that ZIP in your browser and shows your servers, people, and messages more clearly than the raw downloaded files.

Use it when you want to view a Discord data export, browse a Discord data package, or read Discord chat history from the ZIP Discord sends you.

Nothing is uploaded to the internet. The viewer reads the export on your machine and opens at [http://127.0.0.1:8765](http://127.0.0.1:8765).

The screenshots in this README use the included sample export. They do not show a real Discord account.

## Screenshots

### Load an export

![Load screen](docs/screenshots/01-load-export.png)

### Home

![Home screen](docs/screenshots/02-home.png)

### Servers, ordered by messages

![Servers screen](docs/screenshots/03-servers.png)

### People

![People screen](docs/screenshots/04-people.png)

### A conversation

![Conversation screen](docs/screenshots/05-conversation.png)

### Search

![Search screen](docs/screenshots/06-search.png)

### Server page

![Server screen](docs/screenshots/07-server.png)

## What you need

- Python 3
- The ZIP file from your Discord data export

No extra Python packages are required.

## 1. Request your Discord data

1. Open Discord.
2. Go to **User Settings**.
3. Open **Privacy & Safety**, or **Data & Privacy** on newer Discord versions.
4. Choose **Request all of my data** / **Request Data**.
5. Wait for Discord's email. This can take a while.
6. Download the ZIP from that email.

Discord's official export usually contains the messages **you** sent. Messages other people sent you are often missing, so a conversation can look one-sided. Some channel names appear as `Unknown channel`. Profile pictures of other people are not included.

## 2. Start the app

1. Download or clone this project.
2. Open a terminal in the project folder.
3. Start the viewer:

```bash
python3 server.py
```

4. Your browser should open `http://127.0.0.1:8765/`.

If the browser does not open by itself, paste that address into the address bar.

On Windows, use `python server.py` if `python3` is not available.

## 3. Upload your export

1. On the load screen, choose the Discord ZIP, or drop it onto the page.
2. Wait for the viewer to read the file.
3. The home screen then shows your servers, people, and recent messages.

You can also place the ZIP next to `server.py` and name it `Archive.zip`, or extract it into a folder named `package`. If one of those is already there, the app opens it automatically.

To try the viewer without your own data, click **Try the sample export**.

## How to use it

- **Search** servers, people, or message text from the box at the top.
- **Servers** lists the servers in your export. Use **Order by** to sort by most messages, fewest messages, or most recent. Servers with no messages are useful to find and hide.
- Open a server to see its exported channels, then open a channel to read the messages.
- **People** lists direct messages and group chats. They can also be ordered by message count.
- **Open in Discord** jumps to that conversation or server in the Discord app, if you are signed in.
- **Rejoin** appears when the export still contains the invite you used. Old invites can expire. If you left a server and have a new invite, paste it on the server page and save it.
- **Remove** hides a server, person, conversation, or message from this viewer. The original Discord ZIP is not changed.
- **Removed records** on the home screen lets you restore anything you hid.

Removed items are stored in `archive_prefs.json` on your computer.

## Privacy

- Keep your Discord ZIP private. It can contain personal messages.
- Do not commit `package/`, `Archive.zip`, `uploads/`, `archive_prefs.json`, or `invite_cache.json` to GitHub.
- This project ignores those files by default.
- The screenshots and sample export in this repository are fictional.

## Project layout

- `server.py` starts the local viewer.
- `web/` is the browser interface.
- `examples/sample-discord-export.zip` is a made-up export for trying the app.
- `discord_history_explorer.py` is an older desktop version and is not required.

## License

MIT. See [LICENSE](LICENSE).
