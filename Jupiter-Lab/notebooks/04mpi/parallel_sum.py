from array import array

from mpi4py import MPI


def main():
    comm = MPI.COMM_WORLD
    rank = comm.Get_rank()
    size = comm.Get_size()
    upper = 1_000_000

    # Each rank receives one interval. The first ranks get any extra terms.
    terms_per_rank, remainder = divmod(upper, size)
    start = 1 + rank * terms_per_rank + min(rank, remainder)
    count = terms_per_rank + int(rank < remainder)
    local_sum = array("q", [sum(range(start, start + count))])

    # The result needs 64 bits and is written only on rank 0.
    total = array("q", [0]) if rank == 0 else None
    comm.Reduce(local_sum, total, op=MPI.SUM, root=0)

    if rank == 0:
        expected = upper * (upper + 1) // 2
        print(f"MPI processes: {size}")
        print(f"Sum from 1 to {upper:,}: {total[0]:,}")
        print(f"Arithmetic series check: {total[0] == expected}")


if __name__ == "__main__":
    main()
