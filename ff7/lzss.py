#
# ff7.lzss - LZSS compression and decompression algorithms
#
# Copyright (C) Christian Bauer <www.cebix.net>
#
# Permission to use, copy, modify, and/or distribute this software for any
# purpose with or without fee is hereby granted, provided that the above
# copyright notice and this permission notice appear in all copies.
#


# Final Fantasy VII uses references with 12-bit offsets and 4-bit lengths,
# corresponding to a 4096-byte window, and reference lengths in the range
# 3..18 bytes.
WSIZE = 0x1000    # window size
WMASK = 0x0fff    # window offset bit mask

MAX_REF_LEN = 18  # maximum reference length
MIN_REF_LEN = 3   # minimum reference length


# Decompress an 8-bit string from LZSS format.
def decompress(data):

    # Input offset and input size
    i = 0
    dataSize = len(data)

    # Output offset and output data
    j = 0
    output = bytearray()

    while i < dataSize:

        # Read next flags byte
        flags = data[i]
        i += 1

        # Process 8 literals or references
        for bit in range(8):
            if i >= dataSize:
                break

            if flags & (1 << bit):

                # Copy literal value
                output.append(data[i])
                i += 1
                j += 1

            else:

                # Resolve dictionary reference
                # (strange encoding: lower 8 bits of offset in first byte,
                # upper 4 bits of offset in upper 4 bits of second byte)
                if i + 1 >= dataSize:
                    break  # truncated stream: the trailing reference token is incomplete
                offset = data[i] | ((data[i+1] & 0xf0) << 4)
                length = (data[i+1] & 0x0f) + MIN_REF_LEN
                i += 2

                ref = j - ((j + 0xfee - offset) & 0xfff)
                while length > 0:
                    if ref < 0 or ref >= j:
                        # references before the start of the output, or pointing at the
                        # write head, resolve to zero bytes
                        output.append(0)
                    else:
                        output.append(output[ref])

                    j += 1
                    ref += 1
                    length -= 1

    return output


# Dictionary for LZSS compression
class Dictionary:

    # Initialize the dictionary.
    def __init__(self):

        # For each reference length there is one dictionary mapping substrings
        # to dictionary offsets.
        self.d = [{} for i in range(0, MAX_REF_LEN + 1)]
        self.ptr = 0

        # For each reference length there is also a reverse dictionary
        # mapping dictionary offsets to substrings. This makes removing
        # dictionary entries more efficient.
        self.r = [{} for i in range(0, MAX_REF_LEN + 1)]

    # Add all initial substrings of a string to the dictionary.
    def add(self, s):
        s = bytes(s)

        maxLength = MAX_REF_LEN
        if maxLength > len(s):
            maxLength = len(s)

        offset = self.ptr

        # Generate all substrings
        for length in range(MIN_REF_LEN, maxLength + 1):
            substr = s[:length]

            # Remove obsolete mapping, if present
            try:
                prevOffset = self.d[length][substr]
                del self.r[length][prevOffset]
            except KeyError:
                pass

            try:
                prevSubstr = self.r[length][offset]
                del self.d[length][prevSubstr]
            except KeyError:
                pass

            # Add new mapping
            self.d[length][substr] = offset
            self.r[length][offset] = substr

        # Advance dictionary pointer
        self.ptr = (self.ptr + 1) & WMASK

    # Find any of the initial substrings of a string in the dictionary,
    # looking for long matches first. Returns an (offset, length) tuple if
    # found. Raises KeyError if not found.
    def find(self, s):
        s = bytes(s)

        maxLength = MAX_REF_LEN
        if maxLength > len(s):
            maxLength = len(s)

        for length in range(maxLength, MIN_REF_LEN - 1, -1):
            substr = s[:length]

            try:
                offset = self.d[length][substr]
                if offset != self.ptr:  # the FF7 LZSS decompressor can't handle this case
                    return (offset, length)
            except KeyError:
                pass

        raise KeyError


# Compress an 8-bit string to LZSS format.
def compress(data):
    dictionary = Dictionary()

    # Prime the dictionary
    dictionary.ptr = WSIZE - 2*MAX_REF_LEN
    for i in range(MAX_REF_LEN):
        dictionary.add(b'\0' * (MAX_REF_LEN - i) + data[:i])

    # Output data
    output = bytearray()

    i = 0
    dataSize = len(data)

    while i < dataSize:

        # Accumulated output chunk
        accum = bytearray()

        # Process 8 literals or references at a time
        flags = 0
        for bit in range(8):
            if i >= dataSize:
                break

            # Next substring in dictionary?
            try:
                substr = data[i:i + MAX_REF_LEN]
                offset, length = dictionary.find(substr)

                # Yes, append dictionary reference
                accum.append(offset & 0xff)
                accum.append(((offset >> 4) & 0xf0) | (length - MIN_REF_LEN))

                # Update dictionary
                for j in range(length):
                    dictionary.add(data[i + j:i + j + MAX_REF_LEN])

                i += length

            except KeyError:

                # Append literal value
                v = data[i]
                accum.append(v)

                flags |= (1 << bit)

                # Update dictionary
                dictionary.add(data[i:i + MAX_REF_LEN])

                i += 1

        # Chunk complete, add to output
        output.append(flags)
        output.extend(accum)

    return output


# Run unit tests for compress()
def unit_test():
    import os

    test_cases = [
        ("Small Random", os.urandom(100)),
        ("Large Random (Worst Case)", os.urandom(100000)),
        ("Highly Repetitive (Best Case)", b"ABCDE12345" * 2000),
        ("Patterned Data", bytes([i % 256 for i in range(20000)])), # Sequential bytes
    ]

    print(f"{'Test Case':<30} | {'Status':<6} | {'Orig Len':<8} | {'Comp Len':<8} | {'Ratio'}")
    print("-" * 70)

    for name, data in test_cases:
        len_orig, len_comp, ratio = len(data), 0, 0
        try:
            comp_data = compress(data)

            len_comp = len(comp_data)
            ratio = len_orig / len_comp

            # Decompress to verify integrity
            decomp_data = decompress(comp_data)

            status = "PASS" if (data == decomp_data) else "FAIL"
        except Exception as e:
            status = f"ERR({type(e).__name__})"

        print(f"{name:<30} | {status:<6} | {len_orig:<8} | {len_comp:<8} | {ratio:.2f}")

if __name__ == "__main__":
    unit_test()
