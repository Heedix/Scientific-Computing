from mpi4py import MPI


def main():
    comm = MPI.COMM_WORLD
    rank = comm.Get_rank()

    if comm.Get_size() < 2:
        if rank == 0:
            print("Start this program with at least two MPI processes.")
        return 1

    tag = 0
    if rank == 0:
        comm.send("Send and Receive", dest=1, tag=tag)

    if rank == 1:
        message = comm.recv(source=0, tag=tag)
    else:
        message = "no message."

    print(f"Process {rank}: {message}", flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
