import logging
import socket
import threading
import time

_LOGGER = logging.getLogger(__name__)


class TcpServer:
    def __init__(self, host="0.0.0.0", port=9800, callback=None):
        self.__host = host
        self.__port = port
        self.__running = False
        self.__server = None
        self.__sockMap: dict[str, socket.socket] = {}
        self.__client_threads: list[threading.Thread] = []
        self.__lock = threading.Lock()
        self.__callback = callback

    def stop(self):
        """TCP 服务关闭."""
        if not self.__running:
            return
        with self.__lock:
            self.__callback = None
        self.__running = False

        try:
            self.__server.shutdown(socket.SHUT_RDWR)
        except OSError as e:
            _LOGGER.info("server shutdown--->%s", str(e))

        for sock in self.__sockMap.values():
            try:
                sock.shutdown(socket.SHUT_RDWR)
            except OSError as e:
                print(e)

        self.__sockMap.clear()

        for thread in self.__client_threads:
            if thread.is_alive():
                thread.join(timeout=2.0)

        self.__client_threads.clear()
        # _LOGGER.info("TCP服务器已完全关闭")

    def startup(self):
        """TCP 服务启用."""
        if self.__running:
            return
        server_thread = threading.Thread(target=self.__run, daemon=True)
        server_thread.start()

    def send(self, clientId: str, data: bytes):
        """发送数据."""
        # _LOGGER.info("to %s send data %s", clientId, data.hex())
        for k, client_sock in self.__sockMap.items():
            if clientId == k:
                client_sock.sendall(data)
            break

    def __run(self):
        self.__running = True
        server = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        server.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        server.bind((self.__host, self.__port))
        server.listen(5)
        server.settimeout(2)  # 设置超时以便定期检查运行状态

        self.__server = server
        # _LOGGER.info("TCP服务器启动,监听 %s:%d", self.__host, self.__port)

        try:
            while self.__running:
                try:
                    client_socket, client_addr = server.accept()
                    # client_socket.settimeout(2)
                    self.__sockMap[f"{client_addr[0]}:{client_addr[1]}"] = client_socket
                    client_thread = threading.Thread(
                        target=self.__handle_client, args=(client_socket, client_addr)
                    )
                    client_thread.start()

                    self.__client_threads.append(client_thread)
                except TimeoutError:
                    # print("服务器超时...")
                    continue
                except Exception as e:
                    # _LOGGER.info("TCP服务器发生错误: %s", str(e))
                    break
        except Exception as e:
            _LOGGER.info("TCP服务器发生错误: %s", str(e))
        finally:
            _LOGGER.info("TCP关闭服务器")
            self.stop()

    def __handle_client(self, client_socket: socket.socket, client_address):
        client_id = f"{client_address[0]}:{client_address[1]}"
        # _LOGGER.info("TCP客户端 %s 已连接  %d", client_id, len(self.__sockMap))

        try:
            while self.__running:
                try:
                    data = client_socket.recv(1024)
                    if not data:
                        _LOGGER.info("TCP客户端断开,没有读到数据")
                        break
                    # _LOGGER.info("从%s 读取的数据长度为:%d", client_id, len(data))

                    with self.__lock:
                        if self.__callback is not None:
                            self.__callback(client_id, data)
                except TimeoutError:
                    # _LOGGER.info("客户端接收超时,继续等待...")
                    continue
                except ConnectionResetError:
                    _LOGGER.info("TCP客户端 %s 异常断开", client_id)
                    break
            # _LOGGER.info("TCP服务器已关闭,客户端读取数据结束...")
        except Exception as e:
            _LOGGER.info("处理TCP %s 时出错: %s", client_id, str(e))
        finally:
            # 关闭连接
            client_socket.close()
            self.__sockMap.pop(client_id, None)
            # _LOGGER.info("TCP客户端 关闭 %s 的连接  %d", client_id, len(self.__sockMap))


def received_data_callback(clientId: str, data: bytes):
    """客户端接收数据Callback."""
    print(f"收到来自{clientId}的数据：{data.hex()}")


def run():
    server = TcpServer("0.0.0.0", 9800, received_data_callback)
    try:
        server.startup()
        count = 0
        while True:
            time.sleep(2)
            count = count + 1
            if count > 10:
                server.stop()
    except KeyboardInterrupt:
        print("\n服务器已停止")


if __name__ == "__main__":
    run()
