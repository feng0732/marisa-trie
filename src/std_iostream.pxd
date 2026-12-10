cdef extern from "<streambuf>" namespace "std" nogil:
    cdef cppclass streambuf:
        pass

cdef extern from "<istream>" namespace "std" nogil:
    cdef cppclass istream(streambuf):
        istream() except +
        istream(streambuf* sb) except +
        istream& read (char* s, int n) except +

    cdef cppclass ostream(streambuf):
        ostream() except +
        ostream(streambuf* sb) except +
        ostream& write (char* s, int n) except +
