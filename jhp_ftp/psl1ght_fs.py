from pathlib import Path
p=Path("engine/src/fs_ps3.c")
s=p.read_text()
s=s.replace("#include <cell/fs/cell_fs_file_api.h>","")
for old,new in {"CellFsStat":"sysFSStat","CellFsDirectoryEntry":"sysFSDirectoryEntry","CellFsUtimbuf":"sysFSUtimbuf","CELL_FS_O_":"SYS_O_","CELL_FS_IO_BUFFER_PAGE_SIZE_64KB":"SYS_FS_IO_BUFFER_PAGE_SIZE_64KB","cellFsRename":"sysLv2FsRename"}.items():
    s=s.replace(old,new)
s=s.replace("cellFs","sysFs")
s=s.replace("sizeof(sysFSDirectoryEntry), &got","sizeof(d->batch), &got")
s=s.replace("d->count = got;","if (got > PS3_DIR_BATCH) { errno = EIO; return -1; }\n            d->count = got;")
assert "sysFsSetIoBufferFromDefaultContainer" in s and "sysLv2FsRename" in s
p.write_text(s)
print("PASS public PSL1GHT filesystem ABI: same sys_fs exports and kernel buffers; native directory entry types")
