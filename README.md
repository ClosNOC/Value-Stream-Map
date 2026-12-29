# Value stream maps

See where the time goes between a customer asking for something and having it: how long each step takes, what has to stay, what could change, and where to start.

It runs on your own computer. There is no account, and your maps are not sent anywhere.

## Start it (Windows)

1. Download the newest zip file from the **Releases** page of this project, and unpack it (right-click, Extract All) inside your own user folder, such as Documents. Do not use a shared drive: anyone who can change the program can change what it does.
2. Double-click **Start Value Stream Maps**.
3. Your browser opens. Choose **Start my own map**, or **Open a file I was sent**.

The first start takes a few minutes and needs the internet, because it fetches the parts the program is made of. It may ask to install one small helper, [uv](https://docs.astral.sh/uv/). After that it works offline. Close the black window to stop.

Windows may warn that it does not know the file, because it is not signed. You can check the zip against the checksum on the Releases page. On a company computer, ask your IT department first.

On macOS and Linux, install uv and run `./start.sh`.

## Good to know

- **Your maps** are kept in one folder of your user account: `%LOCALAPPDATA%\ValueStreamMaps` on Windows. A new version of the program does not touch them.
- **Make a backup** with Dependencies, Download backup. Archived maps are left out of it.
- **To send someone your maps**, send them that file. They get a copy of their own.
- **The Feedback button** keeps your comments on your computer. You save them to a file and send it yourself.
- **AI assistants** are optional. If you connect one, what it reads goes to the company that runs it: see [McpServer](docs/McpServer.md).
- The numbers are only as good as the times you enter. They are advice, not decisions.

## More

- [How every number is worked out](docs/MetricDictionary.md)
- [Security: what is protected and what is not](docs/Security.md)
- [The file format](docs/FileFormat.md)
- [Working on the program](docs/Development.md)

## Contributing

Never put a real company's maps, names or figures in an issue, a test or a pull request. Make up something neutral, such as "Step A".

## Credits

The mapping method follows Karen Martin and Mike Osterling, *Value Stream Mapping* (2013). This project is independent of them and of their publisher.

Copyright 2026 The Value Stream Maps contributors. Licence: [Apache 2.0](LICENSE). The fonts, Source Sans 3 and Source Serif 4, are under the SIL Open Font License.
