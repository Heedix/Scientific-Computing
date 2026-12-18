from array import array
import sys

from mpi4py import MPI


ROUND_TAG = 0
STOP_TAG = 1
DURATION_SECONDS = 30
MESSAGE_SIZES = (2**20, 2**21)


def measure(comm, rank, message_bytes):
    payload = bytearray(message_bytes)
    buffer = [payload, MPI.BYTE]
    comm.Barrier()

    if rank == 1:
        status = MPI.Status()
        while True:
            comm.Recv(buffer, source=0, tag=MPI.ANY_TAG, status=status)
            if status.Get_tag() == STOP_TAG:
                return None
            comm.Send(buffer, dest=0, tag=ROUND_TAG)

    round_times = array("d")
    deadline = MPI.Wtime() + DURATION_SECONDS
    while True:
        started = MPI.Wtime()
        if started >= deadline:
            break
        comm.Send(buffer, dest=1, tag=ROUND_TAG)
        comm.Recv(buffer, source=1, tag=ROUND_TAG)
        round_times.append(MPI.Wtime() - started)

    # A separate tag tells rank 1 that this size has no more rounds.
    comm.Send([b"", MPI.BYTE], dest=1, tag=STOP_TAG)
    return round_times


def main():
    comm = MPI.COMM_WORLD
    rank = comm.Get_rank()
    if comm.Get_size() != 2:
        if rank == 0:
            print("Start this program with exactly two MPI processes.", file=sys.stderr)
        return 1

    if rank == 0:
        print("round_trip_seconds,message_bytes")

    for message_bytes in MESSAGE_SIZES:
        round_times = measure(comm, rank, message_bytes)
        # Print after measuring so terminal I/O stays outside the timed rounds.
        if rank == 0:
            for elapsed in round_times:
                print(f"{elapsed:.9f},{message_bytes}")

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
