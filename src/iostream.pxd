from std_iostream cimport streambuf, istream, ostream
from trie cimport Trie

cdef extern from *:
    """
    #include <streambuf>
    #include <cstring>
    #include <cstddef>

    namespace marisa_trie {

    // Writes into a caller-owned, fixed-size buffer.  The marisa serializer
    // emits exactly ``Trie::io_size()`` bytes, so the buffer must be large
    // enough; if it is not, ``overflowed`` records that the output was
    // truncated instead of silently corrupting memory.  Serializing straight
    // into the destination object means no temporary copy of the trie ever
    // coexists with the result.
    class BufferWriteStreamBuf : public std::streambuf {
     public:
      BufferWriteStreamBuf(char *data, std::size_t size) : overflowed_(false) {
        setp(data, data + size);
      }
      bool overflowed() const { return overflowed_; }
     protected:
      std::streamsize xsputn(const char *s, std::streamsize n) override {
        if (n > (epptr() - pptr())) {
          overflowed_ = true;
          return 0;
        }
        std::memcpy(pptr(), s, (std::size_t)n);
        pbump((int)n);
        return n;
      }
      int_type overflow(int_type c) override {
        if (c == traits_type::eof()) {
          return traits_type::not_eof(c);
        }
        if (pptr() == epptr()) {
          overflowed_ = true;
          return traits_type::eof();
        }
        *pptr() = traits_type::to_char_type(c);
        pbump(1);
        return c;
      }
     private:
      bool overflowed_;
    };

    // Reads from a caller-owned, immutable buffer.  Deserializing straight
    // out of the source bytes avoids the stringstream copy that used to
    // duplicate the whole blob while loading.
    class BufferReadStreamBuf : public std::streambuf {
     public:
      BufferReadStreamBuf(const char *data, std::size_t size) {
        char *p = const_cast<char *>(data);
        setg(p, p, p + size);
      }
    };

    // Reads only the absolute byte range [start, end) of a caller-owned
    // buffer.  Allows deserializing one piece of a composed blob (for example
    // the key trie or value trie inside a StringTrie) with no Python-level
    // slice copy.
    class BufferRangeReadStreamBuf : public std::streambuf {
     public:
      BufferRangeReadStreamBuf(const char *data, std::size_t start,
                               std::size_t end) {
        char *p = const_cast<char *>(data);
        setg(p + start, p + start, p + end);
      }
    };

    }  // namespace marisa_trie
    """
    cdef cppclass BufferWriteStreamBuf "marisa_trie::BufferWriteStreamBuf"(streambuf):
        BufferWriteStreamBuf(char* data, size_t size) except +
        bint overflowed()
    cdef cppclass BufferReadStreamBuf "marisa_trie::BufferReadStreamBuf"(streambuf):
        BufferReadStreamBuf(const char* data, size_t size) except +
    cdef cppclass BufferRangeReadStreamBuf "marisa_trie::BufferRangeReadStreamBuf"(streambuf):
        BufferRangeReadStreamBuf(const char* data, size_t start, size_t end) except +


cdef extern from "<marisa/iostream.h>" namespace "marisa" nogil:

    istream &read(istream &stream, Trie *trie)
    ostream &write(ostream &stream, Trie &trie)
