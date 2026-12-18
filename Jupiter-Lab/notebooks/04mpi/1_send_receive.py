from mpi4py import MPI

comm = MPI.COMM_WORLD
rank = comm.Get_rank()

tag = 0
if rank == 0:
    comm.send("Send and Receive", dest=1, tag=tag)

if rank == 1:
    message = comm.recv(source=0, tag=tag)
else:
    message = "no message."

print(f"Process {rank}: {message}", flush=True)
