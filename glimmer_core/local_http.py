"""Bound a local model HTTP exchange by a monotonic wall-time deadline."""
import http.client
import socket
import threading
import time


def post(host,port,raw,headers,deadline,max_bytes,status_error):
    if host not in ('127.0.0.1','::1'):raise ValueError('Numeric loopback required.')
    left=deadline-time.monotonic()
    if left<=0:raise TimeoutError('Model deadline expired.')
    conn=http.client.HTTPConnection(host,port,timeout=min(300,left))
    timer=None;response=None
    def expired():return time.monotonic()>=deadline
    try:
        conn.connect()
        sock=conn.sock
        if expired():raise TimeoutError('Model deadline expired.')
        def stop_socket():
            try:sock.shutdown(socket.SHUT_RDWR)
            except OSError:pass
        # Capture the connected socket before the response, which may detach it.
        timer=threading.Timer(max(0,deadline-time.monotonic()),stop_socket)
        timer.daemon=True;timer.start()
        conn.request('POST','/v1/chat/completions',body=raw,headers=headers)
        response=conn.getresponse()
        if response.status!=200:raise RuntimeError(status_error(response.status))
        body=response.read(max_bytes+1)
        if expired():raise TimeoutError('Model deadline expired.')
        if len(body)>max_bytes:raise ValueError('Response too large.')
        return body
    except (OSError,http.client.HTTPException) as exc:
        if expired():raise TimeoutError('Model deadline expired.') from exc
        if isinstance(exc,http.client.HTTPException):raise RuntimeError('Invalid local HTTP response.') from exc
        raise
    finally:
        if timer is not None:timer.cancel();timer.join()
        if response is not None:response.close()
        conn.close()
