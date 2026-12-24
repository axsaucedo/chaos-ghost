all: test_till

test_till: test_till.c till.c till.h
	cc -Wall -o test_till test_till.c till.c

test: all
	./test_till

.PHONY: all test
