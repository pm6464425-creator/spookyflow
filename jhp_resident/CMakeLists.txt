cmake_minimum_required(VERSION 3.20)
project(jhp_resident C ASM)
include(ps3-self)
add_executable(jhp-resident resident.c ../jhp_ftp/diag.c ../jhp_ftp/disk.c
  ../engine/src/thread.c ../engine/src/pollset.c ../engine/src/resolve.c
  ../engine/src/listing.c ../engine/src/utf8.c ../engine/src/fs_mem.c
  ../engine/src/fs_rooted.c ../engine/src/fs_ps3.c ../engine/src/client.c
  ../engine/src/dispatch.c ../engine/src/transfer.c ../engine/src/datachan.c
  ../engine/src/commands.c ../engine/src/server.c ../engine/src/tls.c)
target_compile_features(jhp-resident PRIVATE c_std_11)
target_compile_definitions(jhp-resident PRIVATE OPFTP_PS3=1)
target_compile_options(jhp-resident PRIVATE -O2 -fno-jump-tables -fno-stack-protector)
target_include_directories(jhp-resident PRIVATE ../engine/include ../engine/src ../jhp_ftp)
target_link_libraries(jhp-resident PRIVATE sysfs net lv2 rt m)
ps3_add_prx(jhp-resident OUTPUT jhp_ftp_turbo.prx SIGN)
