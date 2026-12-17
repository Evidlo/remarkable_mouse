# Evan Widloski - 2019-02-23
# Use reMarkable as mouse input

import argparse
import importlib
import logging
import os
import sys
from getpass import getpass

import paramiko
import paramiko.agent
import paramiko.config

from .common import reMarkable1, reMarkable2, reMarkablePro

logging.basicConfig(format='%(message)s')
log = logging.getLogger('remouse')

default_key = os.path.expanduser('~/.ssh/remarkable')
config_path = os.path.expanduser('~/.ssh/config')


def connect_rm(*, address, key, password, use_agent=False):
    """
    Open a remote input device via SSH.

    Args:
        address (str): address to reMarkable
        key (str, optional): path to reMarkable ssh key
        password (str, optional): reMarkable ssh password
        use_agent (bool, optional): use the ssh agent to load keys if key and
            password are not provided
    Returns:
        (reMarkable1 | reMarkable2 | reMarkablePro): detected device, holding the
            SSH client and providing pen/touch/button event streams
    """
    log.debug("Connecting to input '{}'".format(address))

    client = paramiko.SSHClient()
    client.set_missing_host_key_policy(paramiko.AutoAddPolicy())

    pkey = None

    agent = paramiko.agent.Agent()

    # lookup "remarkable" in ssh config
    config_entry = {}
    if os.path.exists(config_path):
        config = paramiko.config.SSHConfig.from_path(config_path)
        config_entry = config.lookup('remarkable')

    # open key at provided path
    def use_key(key):
        for key_type in [paramiko.RSAKey, paramiko.Ed25519Key, paramiko.ECDSAKey]:
            try:
                pkey = key_type.from_private_key_file(os.path.expanduser(key))
                break
            except paramiko.ssh_exception.PasswordRequiredException:
                passphrase = getpass(
                    "Enter passphrase for key '{}': ".format(os.path.expanduser(key))
                )
                # try to read the file again, this time with the password
                for key_type in [paramiko.RSAKey, paramiko.Ed25519Key, paramiko.ECDSAKey]:
                    try:
                        pkey = key_type.from_private_key_file(os.path.expanduser(key), password=passphrase)
                        break
                    except paramiko.ssh_exception.SSHException:
                        continue
                break
            except paramiko.ssh_exception.SSHException:
                continue
        return pkey

    # use provided key
    if key is not None:
        password = None
        pkey = use_key(key)
    # fallback to "remarkable" entry in ssh config
    elif 'identityfile' in config_entry and len(config_entry['identityfile']) > 0 and not use_agent:
        password = None
        pkey = use_key(config_entry['identityfile'][0])
    # fallback to user-provided password
    elif password is not None:
        pkey = None
    # fallback to default pubkey location
    elif os.path.exists(default_key) and not use_agent:
        password = None
        pkey = use_key(default_key)
    # finally prompt user for password
    elif not agent.get_keys():
        password = getpass(
            "Password for '{}': ".format(address)
        )
        pkey = None

    # agent keys may require rsa-sha2, which old reMarkable dropbear versions lack
    disabled_algorithms = (
        None if use_agent
        else dict(pubkeys=["rsa-sha2-512", "rsa-sha2-256"])
    )
    client.connect(
        address,
        username='root',
        password=password,
        pkey=pkey,
        look_for_keys=False,
        disabled_algorithms=disabled_algorithms
    )

    session = client.get_transport().open_session()

    paramiko.agent.AgentRequestHandler(session)

    pen_file = client.exec_command(
        'readlink -f /dev/input/touchscreen0'
    )[1].read().decode('utf8').rstrip('\n')

    # detect reMarkable version
    # https://github.com/Eeems/oxide/issues/48#issuecomment-690830572
    if pen_file == '/dev/input/event0':
        # rM 1
        rm = reMarkable1(client)
    elif pen_file == '/dev/input/event1':
        # rM 2
        rm = reMarkable2(client)
    elif pen_file in ('/dev/input/event2', '/dev/input/event3'):
        # rM Pro (touchscreen0 points to event3 on software 3.16+)
        rm = reMarkablePro(client)
    else:
        raise ValueError(f"Could not detect reMarkable version. {pen_file}")

    log.debug(f"Detected {type(rm).__name__}")
    log.debug(f'Pen:{rm.pen_file}\nTouch:{rm.touch_file}\nButton:{rm.button_file}')

    return rm

def run_remote(client, cmd):
    """Run a command on the reMarkable and block until it exits.

    Args:
        client (paramiko.SSHClient): active SSH connection to the device
        cmd (str): shell command to run

    Returns:
        (int): exit status of the command
    """
    _, stdout, _ = client.exec_command(cmd)
    return stdout.channel.recv_exit_status()

def main():
    rm = None
    ui_stopped = False
    try:
        parser = argparse.ArgumentParser(description="use reMarkable tablet as a mouse input")
        parser.add_argument('--debug', action='store_true', default=False, help="enable debug messages")
        parser.add_argument('--key', type=str, metavar='PATH', help="ssh private key")
        parser.add_argument(
            '--use_agent', action='store_true', default=False,
            help="use ssh agent to load keys when not supplying a key or password"
        )
        parser.add_argument('--password', default=None, type=str, help="ssh password")
        parser.add_argument('--address', default='10.11.99.1', type=str, help="device address")
        parser.add_argument('--mode', default='fill', choices=['fit', 'fill', 'stretch'], help="""Scale setting.
        Fit (default): take up the entire tablet, but not necessarily the entire monitor.
        Fill: take up the entire monitor, but not necessarily the entire tablet.
        Stretch: take up both the entire tablet and monitor, but don't maintain aspect ratio.""")
        parser.add_argument('--orientation', default='right', choices=['top', 'left', 'right', 'bottom'], help="position of tablet buttons")
        parser.add_argument('--monitor', default=0, type=int, metavar='NUM', help="monitor to output to")
        parser.add_argument('--region', action='store_true', default=False, help="Select the output area (drag a rectangle on Hyprland or Sway). Overrides --monitor")
        parser.add_argument('--threshold', metavar='THRESH', default=600, type=int, help="stylus pressure threshold (default 600)")
        parser.add_argument(
            '--pressure', action='store_true', default=False,
            help="support pen pressure on Linux (evdev, requires /dev/uinput access) or Windows"
        )
        parser.add_argument(
            '--evdev', action='store_true', default=False,
            help="(deprecated) alias for --pressure"
        )
        parser.add_argument(
            '--stopui', action='store_true', default=False,
            help="forcibly stop reMarkable UI while connected (DOES NOT SAVE OPEN DOCUMENTS)"
        )

        args = parser.parse_args()

        if args.debug:
            log.setLevel(logging.DEBUG)
            print('Debugging enabled...')
        else:
            log.setLevel(logging.INFO)

        # ----- Connect to device -----

        rm = connect_rm(
            address=args.address,
            key=args.key,
            password=args.password,
            use_agent=args.use_agent,
        )
        print("Connected to", args.address)

        if args.stopui:
            print("--stopui argument passed. Forcibly stopping reMarkable UI...")
            print("UI will be restarted when remarkable_mouse is exited.")
            print(
                "If connection is lost before UI restarts, reboot the device by holding "
                "the power button for 10 seconds, waiting 5 seconds, then holding it "
                "for 2 seconds."
            )
            ui_stopped = True
            run_remote(rm.client, 'systemctl stop xochitl')

        # ----- Handle events -----

        pressure_backends = {'linux': 'evdev', 'win32': 'winpen'}
        backend = (
            pressure_backends.get(sys.platform, 'pynput')
            if args.pressure or args.evdev else 'pynput'
        )
        if (args.pressure or args.evdev) and backend == 'pynput':
            log.warning(f"Pen pressure not supported on {sys.platform}")
        if sys.platform == 'linux' and (
            os.getenv('SWAYSOCK') or os.getenv('HYPRLAND_INSTANCE_SIGNATURE')
        ):
            backend = 'wayland'
        log.debug(f"Using {backend} backend")
        read_tablet = importlib.import_module(f'remarkable_mouse.{backend}').read_tablet

        read_tablet(
            rm,
            orientation=args.orientation,
            monitor_num=args.monitor,
            region=args.region,
            threshold=args.threshold,
            mode=args.mode,
        )

    except PermissionError:
        log.error('Insufficient permissions for creating a virtual input device')
        log.error('Check write access to /dev/uinput and run in your desktop session')
        sys.exit(1)
    except KeyboardInterrupt:
        pass
    except EOFError:
        pass
    finally:
        if ui_stopped:
            print("Restarting reMarkable UI...")
            try:
                run_remote(rm.client, 'systemctl start xochitl')
            except Exception as e:
                log.error(f"Failed to restart reMarkable UI: {e}")
                log.error("Run 'systemctl start xochitl' on the device or reboot it")

if __name__ == '__main__':
    main()
