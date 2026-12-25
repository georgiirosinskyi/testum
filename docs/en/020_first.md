## First Run

This section will help you quickly launch **Testum** in a local network.
The system is designed to work **inside your own network**, so you should not open its port to the public internet. This ensures that quiz results remain private and accessible only to users connected to your local environment.

---

### Download and Launch

The easiest way to start using **Testum** is by running the prebuilt binary file.

1. Go to the [Releases](https://github.com/georgiirosinskyi/testum/releases) page on the project’s GitHub repository.
2. Download the binary file that matches your operating system (Windows, macOS, or Linux). On Windows you need a 64-bit Windows 10 or newer.
3. If the file comes as an archive, extract it into any folder you prefer.
4. Run the file:
   - **Windows (Installer):** download `testum-windows-setup.exe`, run the installer, and launch Testum from the Start Menu. Stop Testum before an update or removal: while the server runs, the installer asks you to close it. After the program is removed, your quizzes, archive and settings stay in its folder.
   - **Windows (Portable):** extract `testum-windows.exe.zip`, then double-click `testum-windows.exe` or run it from the command line.
   - **macOS / Linux:** first grant execution permission:
     ```
     chmod +x testum-linux
     ```
     then start it:
     ```
     ./testum-linux
     ```
     On macOS the file is called `testum-macos-apple-silicon` and runs on M1 and newer processors. There is no ready file for Macs with an Intel processor.

#### Important for macOS Users

On first launch on macOS, you'll see a security warning because the binary is not signed by Apple:

![First launch warning](../imgs/mac_first_launch.png)

To allow the application to run:

1. Click **Done** in the warning dialog
2. Open **System Settings** → **Privacy & Security**
3. Scroll to the **Security** section and click **Open Anyway**:

![Open Anyway](../imgs/mac_open_anyway.png)

4. Confirm by clicking **Open Anyway** in the dialog:

![Confirmation dialog](../imgs/mac_open_anyway_2.png)

Testum will now launch normally. This is a one-time procedure — subsequent launches won't require confirmation.

#### Important for Windows Users

Windows Defender or other antivirus software may flag the binary file as a potential threat. **This is normal behavior for applications created with PyInstaller** — it's a well-known false-positive issue ([details on GitHub](https://github.com/pyinstaller/pyinstaller/issues/6754)).

This is **not a virus**. Testum is safe, open-source software. You can:
- Review the source code on [GitHub](https://github.com/georgiirosinskyi/testum)
- Add the file to Windows Defender exclusions
- Use the alternative Python installation method (`pip install testum`)

If you see a warning, allow the application to run or add it to your antivirus's trusted applications list.

---

5. After launching, the admin panel opens in your browser at [http://localhost:8080/admin/](http://localhost:8080/admin/) (from this computer it opens without a key):

![Admin panel: the Overview section](../imgs/en/admin_overview.png)

The admin panel opens on the **Overview**:
- The current quiz with a list to switch to another one, and **Edit** / **Restart** buttons
- A live table of participants: status, progress, points, grade and time (empty right after the start; the picture shows a quiz that is being taken)
- A menu at the top: **Quizzes** (manage quiz files), **Archive** (results and logs of every run), **Settings** and **Access** (the local network URL for other devices)
- The current Testum version and a link to the documentation at the bottom

---

### Files and Folders Created

After the first launch, Testum will automatically create several service files and folders in the same directory as the executable.
They are used to store configuration, results, and diagnostic information.

| File / Folder | Purpose |
|---------------|----------|
| **testum.yaml** | The main configuration file. Stores system parameters, including user registration settings, test format, and general options. If only a `webquiz.yaml` from WebQuiz (the former name of Testum) is there, the server uses it. |
| **quizzes/** | Directory for storing quizzes in YAML format. You can create your own question files or edit the default example that comes included. |
| **archive/** | The archive of quiz runs: every run gets its own folder with the CSV results and the server log. View and download them in the **Archive** section of the admin panel; the log helps to find the cause if something goes wrong. |
| **static/** | The quiz page users see. The server creates it, you don't need to edit it. Only the logos in the page corners (`static/img/top-left.png` and `static/img/top-right.png`) can be replaced with your own pictures under the same names: the server does not overwrite them. |

---

### The First Quiz

When the `quizzes` folder is empty, Testum creates a simple example quiz (`default.yaml`).
This allows you to test the system right away without any additional configuration. The pictures below show another quiz and a "Class" registration field, so your page will look a little different.

To take the quiz:

1. Open [http://localhost:8080](http://localhost:8080) in your browser.

![Quiz registration](../imgs/en/reg_default_test.png)

2. Enter your name (or any test name if you're just checking functionality).
3. Click the **Register** button. When approval is on (`registration.approve: true`, as in the `testum.yaml` created on the first start), approve the user with **Approve** in the **Overview** section of the admin panel, and the quiz starts.

![A quiz question](../imgs/en/quiz_question.png)

4. Answer the questions. After the last one the page shows the result: the grade, the points and the list of questions with your answers.

![Quiz completion](../imgs/en/done_default_test.png)

5. The results are saved as CSV files in the **archive** folder. View and download them (also as XLSX) in the **Archive** section of the admin panel (see [Admin Interface](030_admin.md)). The server log is there too, in case something goes wrong.

#### If the Connection Drops

Wi-Fi in a classroom is not always stable. When the student's device loses the connection to the server, the quiz page does not show an error. It shows a yellow banner at the top, **"Connection to the server lost. Retrying..."**, and keeps repeating the request every few seconds until the server answers. The chosen answer is locked while the page waits, and the quiz continues on its own once the connection is back.

An answer or a registration is never counted twice, even if the server got the first attempt and only the reply was lost. A page opened or reloaded while the server is unreachable also waits for the connection instead of showing the registration form again.

---

### Alternative Launch and Configuration Methods

If you want to configure Testum more flexibly or integrate it into your own scripts, additional launch methods are available:

- **Run via Python:**
  ```
  pip install testum
  testum
  ```

- **Run via Poetry (for developers):**
  ```
  git clone https://github.com/georgiirosinskyi/testum.git
  cd testum
  cd frontend && npm ci && npm run build && cd ..
  poetry install
  poetry run testum
  ```

- **Additional command-line options:**
  - `--config` — specify a custom configuration file path.
  - `--port` — the server port (default 8080).
  - `--master-key` — the key to sign in to the admin panel from other computers of the network.
  - `--quizzes-dir`, `--archive-dir`, `--static` — other folders for quizzes, the results archive and the quiz page.
  - `--url-format` — format of the access addresses shown in the admin panel.
  - `-d` or `--daemon` — run the server in background mode (Linux and macOS only).
  - `--stop`, `--status` — stop or check the status of the background server. Its process number is in the file `testum.pid`.
  - `--version`, `--help` — the program version and the list of all options.

- **The key in an environment variable:** set `TESTUM_MASTER_KEY` instead of `--master-key`.

These capabilities will come in handy if you want to use Testum as part of a larger system or automatically start it when your device boots.

---

### Moving from WebQuiz

Testum used to be called WebQuiz, and its package was `webquizplus`. If you installed it with pip, uninstall it first:

```
pip uninstall webquizplus
pip install testum
```

- The command is now `testum`.
- Environment variables start with `TESTUM_` instead of `WEBQUIZ_`.
- An existing `webquiz.yaml` is still used when there is no `testum.yaml`.
- Files in the old `data/` and `logs/` folders stay on disk but are not moved to the archive.

---

### Troubleshooting

- **The port is in use.** Start the server on another port: `testum --port 8090` or `server.port` in `testum.yaml`.
- **The admin panel does not open from another computer.** It needs the key: `admin.master_key` in `testum.yaml`, or the one set with `--master-key` or `TESTUM_MASTER_KEY`. In the `testum.yaml` created on the first start it is `a1`, so change it to your own. The panel is available only from the local network. After 10 wrong keys within a minute, login from that IP address is refused until the minute passes.
- **Users cannot open the quiz.** Check that they are on the same network, use the address from the **Access** section, and that the computer's firewall allows connections to Testum.
- **A quiz is not in the list.** The file must be in the `quizzes` folder and have the `.yaml` or `.yml` extension. After adding a file, reload the admin page; the server does not need a restart.
- **A quiz does not start.** Open it with **Edit YAML** and click **Validate YAML** to see the errors. Common errors are described in the [quiz file format](050_quiz_format.md).
- **The cause is unclear.** Look at the server log (`server.log`) in the **Archive** section and [open an issue on GitHub](https://github.com/georgiirosinskyi/testum/issues). The log may contain user names and network addresses: remove them before publishing.
