VERSION = '2.1'

'''
2.0 release notes:
- The KCKMCE class is no longer present in KMCEv3.py
  - KCKMCE is moved on to its own project
- Increased error handling with connection tests
- Added `on_join` and `on_leave` events

This release mainly removes KCKMCE and greatly focuses on error handling
to ensure the smoothest experience for players.
'''

import socket

""" CONFIG """
# You can change the config in your file by changing the Config.CONFIG_NAME value
class Config:
    """
    A class containing config values.
    
    You can directly edit these values in your file.
    """
    # Delay for watching for file changes in the log file, in seconds
    # For the best responsiveness, this number should be less than or equal to 0.05 as Minecraft runs itself on 20 ticks per second (1 tick per 0.05s)
    WATCH_DELAY = 0.05

    # Whether to constantly check for a RCON connection.
    # This constantly attempts to silently reconnect if disconnected, which can result in more resource usage.
    # However, it should also improve connectivity, especially if the connection is closed
    CHECK_FOR_CONNECTION = True

    # Whether to print connection-related logs.
    # Critical connection errors will still be printed. However, disabling this will print less
    CONNECTION_LOGS = False

    # Whether to check for updates when starting.
    # Updates are applied automatically by rewriting the file and requires a program restart to be applied.
    CHECK_FOR_UPDATES = True

    # All possible RCON IPs that the script tries
    RCON_IPS = ["0.0.0.0", "127.0.0.1"] + [socket.gethostbyname_ex(socket.gethostname())[2]]

    # The connection test case to use. Can be one of the following options:
    #  none: Always return True without running any commands
    #  help: Runs the `help` command. Does not store anything
    #  list: Runs the `list` command and stores the list of players to self.currentPlayers
    #  version: Runs the `version` command and stores info to self.serverInfo
    # The default option is `list`. If your server runs 1.21.6+, considering switching to `version`
    TEST_CASE = 'list'


""" END OF CONFIG """


import time, re, requests, yaml, threading
from traceback import print_exc
"""
IMPORTED FROM MCRcon:
"""

import argparse
import getpass
import os
import ssl
import select
import struct
import time
import platform

if platform.system() != "Windows":
    import signal


class MCRconException(Exception):
    pass


def timeout_handler(signum, frame):
    raise MCRconException("Connection timeout error")


class MCRcon(object):
    """A client for handling Remote Commands (RCON) to a Minecraft server

    The recommend way to run this client is using the python 'with' statement.
    This ensures that the socket is correctly closed when you are done with it
    rather than being left open.

    Example:
    In [1]: from mcrcon import MCRcon
    In [2]: with MCRcon("10.1.1.1", "sekret") as mcr:
       ...:     resp = mcr.command("/whitelist add bob")
       ...:     print(resp)

    While you can use it without the 'with' statement, you have to connect
    manually, and ideally disconnect:
    In [3]: mcr = MCRcon("10.1.1.1", "sekret")
    In [4]: mcr.connect()
    In [5]: resp = mcr.command("/whitelist add bob")
    In [6]: print(resp)
    In [7]: mcr.disconnect()
    """

    socket = None

    def __init__(self, host, password, port=25575, tlsmode=0, timeout=5):
        self.host = host
        self.password = password
        self.port = port
        self.tlsmode = tlsmode
        self.timeout = timeout
        if platform.system() != "Windows":
            signal.signal(signal.SIGALRM, timeout_handler)

    def __enter__(self):
        self.connect()
        return self

    def __exit__(self, type, value, tb):
        self.disconnect()

    def connect(self):
        self.socket = socket.socket(socket.AF_INET, socket.SOCK_STREAM)

        # Enable TLS
        if self.tlsmode > 0:
            ctx = ssl.create_default_context()

            # Disable hostname and certificate verification
            if self.tlsmode > 1:
                ctx.check_hostname = False
                ctx.verify_mode = ssl.CERT_NONE

            self.socket = ctx.wrap_socket(self.socket, server_hostname=self.host)

        self.socket.connect((self.host, self.port))
        self._send(3, self.password)

    def disconnect(self):
        if self.socket is not None:
            self.socket.close()
            self.socket = None

    def _read(self, length):
        if platform.system() != "Windows":
            signal.alarm(self.timeout)
        data = b""
        while len(data) < length:
            data += self.socket.recv(length - len(data))
        if platform.system() != "Windows":
            signal.alarm(0)
        return data

    def _send(self, out_type, out_data):
        if self.socket is None:
            raise MCRconException("Must connect before sending data")

        # Send a request packet
        out_payload = (
            struct.pack("<ii", 0, out_type) + out_data.encode("utf8") + b"\x00\x00"
        )
        out_length = struct.pack("<i", len(out_payload))
        self.socket.send(out_length + out_payload)

        # Read response packets
        in_data = ""
        while True:
            # Read a packet
            (in_length,) = struct.unpack("<i", self._read(4))
            in_payload = self._read(in_length)
            in_id, in_type = struct.unpack("<ii", in_payload[:8])
            in_data_partial, in_padding = in_payload[8:-2], in_payload[-2:]

            # Sanity checks
            if in_padding != b"\x00\x00":
                raise MCRconException("Incorrect padding")
            if in_id == -1:
                raise MCRconException("Login failed")

            # Record the response
            in_data += in_data_partial.decode("utf8")

            # If there's nothing more to receive, return the response
            if len(select.select([self.socket], [], [], 0)[0]) == 0:
                return in_data

    def command(self, command: str):
        result = self._send(2, command)
        time.sleep(0.003)  # MC-72390 workaround
        return result

""" END OF IMPORT """

def compareVersion(version1: str, version2: str) -> int:
    v1 = list(map(int, version1.split('.')))
    v2 = list(map(int, version2.split('.')))
    n = max(len(v1), len(v2))
    
    for i in range(n):
        num1 = v1[i] if i < len(v1) else 0
        num2 = v2[i] if i < len(v2) else 0
        if num1 < num2:
            return False
        if num1 > num2:
            return True
    return False

def updater(silent = False):
    def log(text: str):
        if not silent:
            print(text)

    log("Checking for updates...")

    # Sites that host, in order
    CDN_SITES = {
        'GitHub': 'https://raw.githubusercontent.com/Kevcore25/MCTools/refs/heads/main/KMCEv3.py',
        'KAF #1': 'https://kaf.kcservers.ca/releases/KMCEv3.py',
        'KAF #2': 'http://vm.kcservers.ca:2585/releases/KMCEv3.py'
    }

    for name, url in CDN_SITES.items():
        try:
            r = requests.get(url, timeout=1)

            # Check status
            if r.status_code != 200:
                raise Exception(f"Returned status code {r.status_code}")
            
            # Get version
            version = r.text.splitlines()[0].split('=', 1)[1].strip().strip("'").strip('"')
            log(f"Found {name} server with version {version} (Current version {VERSION})")

            if compareVersion(version, VERSION):
                with open(os.path.abspath(__file__), 'wb') as f:
                    f.write(r.content)

                log("Current KMCEv3.py is updated!")
                break
        except IndexError:
            log(f"Unable to fetch {name} server due to invalid format")
        except (ConnectionError, requests.ConnectTimeout):
            log(f"Unable to fetch {name} server due to a connection error")
        except Exception as e:
            log(f"Unable to fetch {name} server: {e}")
    else:
        log("The updater did not update the file")

def getBetween(text: str, left: str, right: str):
    return text.split(left, 1)[1].split(right)[0]

def compact_JSON(data: dict | list):
    if isinstance(data, dict):
        data = [data]

    def getv(value) -> str:
        if isinstance(value, str):
            return f'"{value}"'
        elif isinstance(value, bool):
            return str(value).lower()
        elif isinstance(value, dict):
            return compact_JSON(value)
        else:
            return str(value)
    
    result = []
    for part in data:
        text = []
        for k, v in part.items():
            text.append(f'{k}:{getv(v)}')
        result.append('{' + ','.join(text) + '}')
    
    if len(result) == 1:
        final = result[0]
    else:
        final = '[' + ','.join(result) + ']'

    return final.replace('\n', '\\n')

class KMCE:
    def __init__(self, directory: str = ''):
        """
        Creates a connection to KMCE with a base server directory.

        @param directory: The base directory of the server, where the logs folder is contained and the server.properties file
        """

        self.DIRECTORY = directory

        self.currentPlayers = []
        self.serverInfo = {}

        self.chatCommands = {}
        self.chatExpressions = {}
        self.advancementEvents = []
        self.playerJoinEvents = []
        self.playerLeaveEvents = []
        self.lineEvents = []
        self.playerCmdTimes = {}
        self.__currentIPIndex = 0

        self.entityDeaths = []
        self.serverCommands = {}

        self.store_config()
        
    def command(self, command: str): 
        """
        A decorator that runs when the player runs a command.
        This only works on bukkit servers and will not work on Fabric or the vanilla loader.

        @param command: The command the user runs (make sure to contain /)

        The function needs these parameters:
        
        player: The player executing the command
        args: A tuple of strings representing each argument
        """
        def wrapper(func): 
            self.serverCommands[command] = func 
        return wrapper

    def chat_command(self, command: str): 
        """
        A decorator that runs when the user inputs a chat command.

        @param command: The command the user runs

        The function needs these parameters:
        
        player: The player executing the command
        args: A tuple of strings representing each argument
        """
        def wrapper(func): 
            self.chatCommands[command] = func 
        return wrapper

    def expression(self, expression: str): 
        """
        A decorator that runs when the player's chat matches a regex expression.

        The function needs these parameters:
        
        player: The player executing the command
        message: The full message the player sends
        """
        def wrapper(func): 
            self.chatExpressions[expression] = func 
        return wrapper

    def advancement(self): 
        """
        A decorator that runs when the player achieves an advancement.

        The function needs these parameters:
        
        player: The player executing the command
        advancement: The name of the advancement
        """
        def wrapper(func): 
            self.advancementEvents.append(func)
        return wrapper
    
    def on_join(self): 
        """
        A decorator that runs when the player joins the game.

        The function needs these parameters:
        
        player: The player who joined
        """
        def wrapper(func): 
            self.playerJoinEvents.append(func)
        return wrapper

    def on_leave(self): 
        """
        A decorator that runs when the player leaves the game.

        The function needs these parameters:
        
        player: The player who leaves
        reason: The reason for leaving
        """
        def wrapper(func): 
            self.playerLeaveEvents.append(func)
        return wrapper
    
    def line(self): 
        """
        A decorator that runs when the log is updated.

        The function needs these parameters:
        
        line: The text of the line
        """
        def wrapper(func): 
            self.lineEvents.append(func)
        return wrapper

    def chat(self, expression: str):
        return self.chat(expression)

    def entity_death(self):
        """
        A decorator that registers the function to be called when a named entity dies.
        It will give a dictionary as an argument.
        """
        def wrapper(func):
            self.entityDeaths.append(func)
        return wrapper

    def store_config(self):
        """
        Stores the configuration of the server based on the directory
        """

        # Get the RCON information
        try:
            with open(os.path.join(self.DIRECTORY, "server.properties"), 'r') as f:
                properties = f.readlines()

            for property in properties:
                if property.startswith('#'): continue

                key, value = property.split('=')

                match key:
                    case "rcon.port":
                        self.__PORT = int(value)
                    case "rcon.password":
                        self.__PASSWORD = value.rstrip('\n')
                    case "server-ip":
                        serverIP = value.rstrip('\n')
                        if serverIP == "":
                            serverIP = '0.0.0.0'
            self.__RCON = MCRcon('0.0.0.0', self.__PASSWORD, self.__PORT)
        except FileNotFoundError:
            print("Unable to fetch the server.properties file from the current directory")
        except AttributeError:
            print("Unable to initialize the RCON configuration as it cannot find the appropriate config values")
        
        # Get logs location
        self.LOGFILE = os.path.join(self.DIRECTORY, "logs", "latest.log")

    def __try_next(self) -> bool:
        """Attempts to try the next RCON IP and connect to it"""

        # Refresh values just in case
        self.store_config()

        ips = Config.RCON_IPS

        self.__currentIPIndex += 1
        if self.__currentIPIndex >= len(ips):
            self.__currentIPIndex = 0
            self.__RCON = MCRcon(ips[self.__currentIPIndex], self.__PASSWORD, self.__PORT)
            return False

        try:
            if Config.CONNECTION_LOGS:
                print(f"Attempting to try {ips[self.__currentIPIndex]}...")
            self.__RCON = MCRcon(ips[self.__currentIPIndex], self.__PASSWORD, self.__PORT)
            self.__RCON.connect()
            if not self.run_connection_test():
                raise MCRconException("Connection test case failed")
            if Config.CONNECTION_LOGS:
                print("RCON IP switch successful")
            return True
        except (MCRconException, ConnectionError) as e:
            if Config.CONNECTION_LOGS:
                print(f"Failed: {e}")
            self.__try_next()

    def get_rcon_ip(self) -> str:
        return Config.RCON_IPS[self.__currentIPIndex]

    def cooldown(self, player: str, cooldown: float = 0.05) -> bool:
        """
        Returns a boolean value representing whether the player is on CD or not.
        """
        if player in self.playerCmdTimes:
            cmdTimeDiff = time.time() - self.playerCmdTimes[player]
        else:
            cmdTimeDiff = cooldown 
        
        if cmdTimeDiff >= cooldown:
            self.playerCmdTimes[player] = time.time()
            return True
        else:
            return False

    def run_line(self, line: str):
        """Does magic from a MC line"""
        
        """
        Examples on a PaperMC server:

        Running a command (PaperMC only):
        [12:00:00] [Server thread/INFO]: Player issued server command: /command example

        Saying a message:
        On PaperMC: [12:00:00] [Async Chat Thread - #1/INFO]: [Not Secure] <Player> .command example
        On Vanilla: [12:00:00] [Server thread/INFO]: [Not Secure] <Player> .command example

        Named entity died:
        [12:00:00] [Server thread/INFO]: Named entity EntityZombie['Named Zombie'/19208, uuid='798c0dec-db2c-403b-a83e-70e675f539d0', l='ServerLevel[world]', x=0.00, y=0.00, z=0.00, cpos=[0, -7], tl=385, v=true] died: Named Zombie was killed by magic while trying to escape Player
        """

        # First determine of which type
        # Then, parse the line
        # Saying a message
        if "<" in line and ">" in line:
            # Get user and the message.
            # User should be within < and >
            player = getBetween(line, "<", ">")

            # Message should be after >
            message = line.split("> ", 1)[1]

            if self.cooldown(player):
                # Get command
                cmd, *args = message.split(' ')

                if cmd in self.chatCommands:
                    func = self.chatCommands[cmd]
                    func(player, args)
                
                # Expressions
                for expression, func in self.chatExpressions.items():
                    if re.search(expression, message):
                        func(player, message)

        # Running a command.
        # This only works on BUKKIT/PaperMC servers
        # Notice for any below detections, player messages are expected not to work due to satisifying the if statement above
        elif " issued server command " in line:
            # Get user and the command.
            player, command = line.split(" issued server command: ")

            # User cannot contain spaces and will remove the [INFO] and stuff
            player = player.split(" ")[-1]

            cmd, *args = command.split(' ')

            if self.cooldown(player) and cmd in self.serverCommands:
                func = self.serverCommands[args[0]]
                func(player, args)

        # Named entity 
        elif "Named entity" in line:
            # Get XYZ, Entity, death reason, name of entity, UUID and what dimension

            # Get Entity. It is after Named entity and before [
            # Entity contains a Entity<entity> so remove it if it exists
            entity = getBetween(line, "Named entity", "[").replace("Entity", "")

            # Get the LIST object of the named entity
            # First get NAMED ENTITY - [
            # Then get ] before died
            # Afterwards, split by ,
            entityObj = line.split("Named entity", 1)[1].split("[", 1)[1] \
                        .split("died")[0][:2] # The :2 removes the space and ] character at the end
            
            entityObj = entityObj.split(',')

            # Get name. It should be in quotes
            # Get values
            for v in entityObj:
                if v.startswith("uuid="):
                    uuid = getBetween(v, "'", "'")
                elif v.startswith("l="):
                    level = getBetween(v, "'", "'")
                elif v.startswith("x="):
                    x = v.split("=")[1]
                elif v.startswith("y="):
                    y = v.split("=")[1]
                elif v.startswith("z="):
                    z = v.split("=")[1]

            try:
                coords = (float(x), float(y), float(z))
            except NameError:
                coords = None

            # Get death reason
            deathReason = line.split("died: ", 1)[1]

            # Turn into dict
            values = {
                "entity": entity,
                "coords": coords,
                "reason": deathReason,
                "uuid": uuid,
                "level": level
            }

            for func in self.entityDeaths:
                func(values)

        # Assuming vanilla mechanincs
        elif " has made the advancement [" in line:
            text = line.split(': ', 1)[1]

            # Get the player and the advancement
            player, advancement = text.split(' has made the advancement [', 1)

            # Trim advancement (has a ] at the end)
            advancement = advancement[:-1].strip()

            for func in self.advancementEvents:
                func(player.strip(), advancement)

        elif " lost connection: " in line: 
            text = line.split(': ', 1)[1]

            player, reason = text.split(' lost connection: ', 1)

            for func in self.playerLeaveEvents:
                func(player.strip(), reason)

        elif " joined the game" in line: # Can use "logged in with ..." but this is easier to implement
            player = line.split(': ', 1)[1].split(" joined the game")[0]

            for func in self.playerJoinEvents:
                func(player.strip())

        # Run line for generic line events
        for func in self.lineEvents:
            func(line)

    def is_rcon_alive(self) -> bool:
        """
        Passively checks whether the current RCON socket is still connected
        """
        try:
            sock = self.__RCON.socket
        except AttributeError:
            return False
        if sock is None:
            return False

        try:
            # Socket was closed locally
            if sock.fileno() == -1:
                return False

            readable, _, errored = select.select([sock], [], [sock], 0)
            if errored:
                return False
            if readable:
                # Use the raw socket recv so this also works on SSL sockets (which disallow flags)
                data = socket.socket.recv(sock, 1, socket.MSG_PEEK | getattr(socket, 'MSG_DONTWAIT', 0))
                if data == b'':
                    return False
            return True
        except BlockingIOError:
            return True
        except (OSError, ValueError):
            return False

    def check_connection(self):
        """Periodically checks if the RCON connection is still valid, reconnecting only if it is not"""
        delay = 5
        try:
            try:
                self.__RCON
            except AttributeError:
                # No RCON configured; nothing to check
                return

            if not self.is_rcon_alive():
                if Config.CONNECTION_LOGS:
                    print("RCON connection lost, reconnecting...")
                try:
                    self.__RCON.disconnect()
                except Exception:
                    pass

                if self.rcon_connect():
                    print("RCON connected")
                else:
                    print("Cannot connect to RCON, trying again in 10s")
                    delay = 10
        except Exception:
            if Config.CONNECTION_LOGS:
                print_exc()
            delay = 10

        t = threading.Timer(delay, self.check_connection)
        t.daemon = True
        t.start()

    def run_connection_test(self) -> bool:
        # Run a small test command
        match Config.TEST_CASE.lower().strip():
            case 'none':
                return True
            
            case 'help': 
                return len(self.__RCON.command("list")) > 0
            
            case 'list':
                result = self.__RCON.command("list")
                if len(result) > 0:
                    try:
                        self.currentPlayers = result.split(": ", 1)[1].split(", ")
                        if '' in self.currentPlayers: self.currentPlayers.remove('')
                        return True
                    except IndexError:
                        pass

            case 'version':
                result = self.__RCON.command("version")
                if len(result) > 0:
                    try:
                        for ln in result.splitlines()[1:]:
                            k, v = ln.rstrip('\n').split(' = ', 1)
                            self.serverInfo[k] = v

                        return True
                    except IndexError:
                        pass

        return False

    def get_players(self, use_fallback: bool = True) -> list[str]:
        """
        Returns the current players on the server. 

        :param use_fallback: If the connection fails, it will attempt to use the stored value instead
        
        You may also choose to directly read the `currentPlayers` attribute which gets it based on connection test results.
        The `currentPlayers` attribute is less accurate but doesn't require another command to run.
        """
        try:
            return self.run('list').split(": ", 1)[1].split(", ").remove('')
        except IndexError:
            if use_fallback:
                return self.currentPlayers
            
            return []

    def get_server_info(self) -> dict[str, str]:
        """
        Returns the server information gained through `/version`. 
        Only works for 1.21.6+.

        NOTE: All values are of type String. You must convert to int/float as necessary yourself.
        Also, values are stored so the command only runs once; if the server changes later, the program must restart before changes are shown.
        """
        if len(self.serverInfo) == 0:
            for ln in self.run('version').splitlines()[1:]:
                k, v = ln.rstrip('\n').split(' = ', 1)
                self.serverInfo[k] = v      

        return self.serverInfo

    def rcon_connect(self, run_test: bool = True) -> bool:
        try:
            self.__RCON.connect()
            if run_test:
                if self.run_connection_test():
                    return True
                else:
                    print(f"RCON connection test failed, trying other IPs")
                    return self.__try_next()
            else:
                return True
        
        except (MCRconException, ConnectionError):
            if Config.CONNECTION_LOGS:
                print("RCON connection failed, trying other IPs")
            return self.__try_next()
        except Exception as e:
            print(f"RCON connection failed with fatal error: {e}\nTrying other IPs...")
            return self.__try_next()
        
    def start(self):
        """
        Starts the KMCE watcher
        """

        lastMod = os.stat(self.LOGFILE).st_size
        seek = lastMod

        try:
            self.__RCON.connect()
            print("RCON connected.")
        except (ConnectionError, ConnectionRefusedError):
            print("Unable to connect to RCON. Commands will be disabled.")
        except AttributeError:
            print("No RCON is set up, so commands will not work.")

        if Config.CHECK_FOR_CONNECTION:
            self.check_connection()

        if not os.path.exists(self.LOGFILE):
            print(f"The log file ({self.LOGFILE}) cannot be found and this program cannot further continue.")
            exit()

        print("Starting watcher...")


        while True:
            try:
                mod = os.stat(self.LOGFILE).st_size

                # In case file is rewritten with less data
                if mod < lastMod:
                    seek = mod

                if mod != lastMod:
                    # Seek to last pos
                    with open(self.LOGFILE, 'rb') as f:
                        f.seek(seek)
                        data = f.read()

                    seek += len(data)
                    lines = data.decode()

                    for line in lines.splitlines():
                        self.run_line(line.rstrip('\n'))

                    lastMod = mod

                time.sleep(Config.WATCH_DELAY)
            except:
                print_exc()
                time.sleep(3)

    def run(self, command: str, run_test: bool = False) -> str:
        """
        Runs a command to the Minecraft server.
        Only works if RCON is enabled.

        :param command: The command to run
        :param run_test: If true, a test command is ran to see if it works or not
        """
        try:
            if run_test:
                if not self.run_connection_test():
                    self.rcon_connect()

            return self.__RCON.command(command)
        except (MCRconException, BrokenPipeError):
            # Try connecting again
            if self.rcon_connect():
                return self.__RCON.command(command)
            else:
                return ''

    def tellraw(self, player: str, components: dict) -> None:
        """
        Runs the tellraw command to the Minecraft server.
        Only works if RCON is enabled.

        @param command: The command to run
        """
        return self.run(f"tellraw {player} {compact_JSON(components)}")
            
    def get_scoreboard(self, player: str, objective: str) -> int:
        """Function to obtain a scoreboard value of a player"""

        result = self.run(f"scoreboard players get {player} {objective}")

        if "Can't get value of" in result: 
            return 0
        
        try:
            return int(re.search(r'\d+', result.replace(player, "")).group())
        except:
            return 0

# Since 2.0, KCKMCE is moved to its own separate project.
# KMCE now remains its own project and KCKMCE builds on top of KMCE.
# However, to keep some compatability, the KCKMCE class will reference 
# to the KMCE class to at least allow old programs using KCKMCE to run.
KCKMCE = KMCE

if Config.CHECK_FOR_UPDATES:
    updater()