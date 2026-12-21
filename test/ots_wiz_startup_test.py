import http.client
import os
import random
import signal
import socket
import subprocess
import sys
import time
from pathlib import Path

STARTUP_TIMEOUT_SECONDS = 120


def available_port_block():
    candidates = list(range(15000, 20000, 30000))
    random.SystemRandom().shuffle(candidates)
    for port in candidates:
        sockets = []
        try:
            for candidate in (port - 2, port, port + 30000, port + 30001):
                sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
                sockets.append(sock)
                sock.bind(("0.0.0.0", candidate))
            return port
        except OSError:
            pass
        finally:
            for sock in sockets:
                sock.close()
    raise RuntimeError("Could not find an available OTS port block")


def http_listener_responds(host, port):
    connection = http.client.HTTPConnection(host, port, timeout=2)
    try:
        connection.request("GET", "/")
        connection.getresponse()
        return True
    except (OSError, http.client.HTTPException):
        return False
    finally:
        connection.close()


def stop_process_group(process):
    try:
        os.killpg(process.pid, signal.SIGTERM)
    except ProcessLookupError:
        return

    try:
        process.wait(timeout=10)
    except subprocess.TimeoutExpired:
        pass

    try:
        os.killpg(process.pid, signal.SIGKILL)
    except ProcessLookupError:
        pass
    process.wait()


def matching_processes():
    output = subprocess.check_output(["ps", "-eo", "pid=,args="], text=True)
    processes = []
    for line in output.splitlines():
        pid, _, command = line.strip().partition(" ")
        if pid.isdigit():
            processes.append((int(pid), command))
    return processes


def ots_processes_for_user_data(user_data):
    return [
        (pid, command)
        for pid, command in matching_processes()
        if user_data in command
        and ("xdaq.exe" in command or "otsConsoleFwd" in command)
    ]


def stop_process(pid):
    try:
        os.kill(pid, signal.SIGTERM)
    except ProcessLookupError:
        return

    deadline = time.monotonic() + 10
    while time.monotonic() < deadline:
        try:
            os.kill(pid, 0)
        except ProcessLookupError:
            return
        time.sleep(0.1)

    try:
        os.kill(pid, signal.SIGKILL)
    except ProcessLookupError:
        pass


def stop_ots(process, env, user_data):
    kill_error = None
    try:
        result = subprocess.run(
            ["ots", "--kill"],
            env=env,
            input="Y\n",
            text=True,
            timeout=30,
            check=False,
        )
        if result.returncode != 0:
            kill_error = f"'ots --kill' exited with status {result.returncode}"
    except subprocess.TimeoutExpired:
        kill_error = "'ots --kill' timed out"
    finally:
        stop_process_group(process)

    remaining = ots_processes_for_user_data(user_data)
    for pid, _ in remaining:
        stop_process(pid)
    if ots_processes_for_user_data(user_data):
        raise RuntimeError(f"OTS processes remain for USER_DATA={user_data}")
    if kill_error:
        raise RuntimeError(kill_error)


def run_startup_test():
    port = available_port_block()
    env = os.environ.copy()
    env["OTS_WIZ_MODE_MAIN_PORT"] = str(port)
    user_data = env.get("USER_DATA")
    configuration = (
        Path(user_data) / "XDAQConfigurations" / "otsConfiguration_CMake.xml"
        if user_data
        else None
    )
    if configuration is None or not configuration.is_file():
        raise RuntimeError(
            "USER_DATA must contain XDAQConfigurations/"
            "otsConfiguration_CMake.xml before running this test"
        )
    if ots_processes_for_user_data(user_data):
        raise RuntimeError(
            f"Cannot run startup test while OTS processes already use USER_DATA={user_data}"
        )

    host = env.get("THIS_HOST") or env.get("HOSTNAME") or socket.gethostname()
    address = socket.gethostbyname(host)

    process = subprocess.Popen(
        ["ots", "--wiz"],
        env=env,
        start_new_session=True,
    )
    try:
        deadline = time.monotonic() + STARTUP_TIMEOUT_SECONDS
        while time.monotonic() < deadline:
            if http_listener_responds(address, port):
                return
            if process.poll() is not None:
                raise RuntimeError(
                    f"'ots --wiz' exited with status {process.returncode} "
                    f"before listening on {address}:{port}"
                )
            time.sleep(1)
        raise RuntimeError(
            f"'ots --wiz' did not listen on {address}:{port} "
            f"within {STARTUP_TIMEOUT_SECONDS} seconds"
        )
    finally:
        stop_ots(process, env, user_data)


def main():
    try:
        run_startup_test()
    except Exception:
        env = os.environ
        user_data = env.get("USER_DATA")
        hostname = (env.get("HOSTNAME") or socket.gethostname()).split(".", 1)[0]
        if user_data:
            log_file = Path(user_data) / "Logs" / f"otsdaq_quiet_run-wiz-{hostname}.txt"
            print(f"OTS wizard startup log ({log_file}):", file=sys.stderr)
            if log_file.is_file():
                contents = log_file.read_text(errors="replace")
                print(
                    contents,
                    file=sys.stderr,
                    end="" if contents.endswith("\n") else "\n",
                )
            else:
                print("Log file does not exist.", file=sys.stderr)
        raise


if __name__ == "__main__":
    main()
