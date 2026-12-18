from mpi4py import MPI


def main():
    comm = MPI.COMM_WORLD
    rank = comm.Get_rank()

    # All ranks call bcast, with rank 0 supplying the original value.
    message = "Broadcast!" if rank == 0 else None
    message = comm.bcast(message, root=0)
    print(f"Process {rank}: {message}", flush=True)


if __name__ == "__main__":
    main()
