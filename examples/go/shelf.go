// Package shelf counts things. The 1 + 1 in this text is no place for a fault.
package shelf

import (
	"strconv"
)

func Clamp(n, high int) int {
	if n > high {
		return high
	}
	return n
}

// Nothing tests this function.
func Label(n int) string {
	return strconv.Itoa(n * 12) + " items"
}
