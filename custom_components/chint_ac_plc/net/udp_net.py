"""UDP NET."""

import asyncio
import logging
import socket
import struct
import threading
import time

import netifaces

_LOGGER = logging.getLogger(__name__)


class MulticastReceiver:
    def __init__(
        self,
        host: str,
        port: int,
        reveive_callback=None,
    ):
        self.host = host
        self.port = port
        self.__reveive_callback = reveive_callback
        self.__running = False
        self.__sock = None

    def stop(self):
        """关闭组播."""
        self.__running = False
        try:
            self.__sock.shutdown(socket.SHUT_RDWR)
        except Exception as e:
            # _LOGGER.info(f"multicast stop error:{e!s}")
            print("")
        self.__reveive_callback = None

    def start(self):
        """启动组播."""
        if self.__running:
            return
        receiver = threading.Thread(target=self.__receiver_thread, daemon=True)
        receiver.start()

    def send(self, ip: str, port: int, data: bytes):
        """发送数据."""
        reply_addr = (ip, port)
        self.__sock.sendto(data, reply_addr)

    def __receiver_thread(self):
        self.__running = True
        while self.__running:
            time.sleep(1)
            self.__start_receiver()
        # _LOGGER.info("multicast receiver data thread finish...")

    def __start_receiver(self):
        # _LOGGER.info("multicast start...")
        sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM, socket.IPPROTO_UDP)
        sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        sock.bind(("", self.port))

        # 加入组播
        group = socket.inet_aton(self.host)
        mreq = struct.pack("4sL", group, socket.INADDR_ANY)
        sock.setsockopt(socket.IPPROTO_IP, socket.IP_ADD_MEMBERSHIP, mreq)
        sock.setsockopt(socket.IPPROTO_IP, socket.IP_MULTICAST_TTL, 2)
        # 设置接收超时5s
        sock.setsockopt(socket.SOL_SOCKET, socket.SO_RCVTIMEO, struct.pack("ll", 30, 0))

        # 设置非阻塞
        # sock.setblocking(False)

        self.__sock = sock
        # _LOGGER.info(f"multicast监听组播 {self.host}:{self.port}...")

        try:
            while True:
                data, addr = sock.recvfrom(1024)
                if addr is None and not self.__running:
                    # _LOGGER.info(f"\ndata error--->{len(data)}")
                    break
                # _LOGGER.info(f"\n收到来自 {addr} 的消息: {data.hex()}")

                if self.__reveive_callback is not None:
                    self.__reveive_callback(addr[0], addr[1], data)
        except BlockingIOError:
            # _LOGGER.info("\nBlockingIOError 接收已停止")
            print("")
        except KeyboardInterrupt:
            # _LOGGER.info("\n接收已停止")
            raise
        except Exception as e:
            # _LOGGER.info("multicast read error:%s", f"{e}")
            print("")
        finally:
            sock.setsockopt(socket.IPPROTO_IP, socket.IP_DROP_MEMBERSHIP, mreq)
            sock.close()
            # _LOGGER.info("multicast close...")


def run():
    multicast = MulticastReceiver("224.0.1.11", 9527)
    multicast.start()

    try:
        while True:
            time.sleep(2)
    except KeyboardInterrupt:
        print("\n接收已停止")
    except Exception as e:
        print("time.sleep error:", e)
    finally:
        multicast.stop()

    time.sleep(2)


if __name__ == "__main__":
    run()
