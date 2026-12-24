package shelf

import "testing"

func TestClampLow(t *testing.T) {
	if got := Clamp(3, 5); got != 3 {
		t.Errorf("got %d", got)
	}
}

func TestClampHigh(t *testing.T) {
	if got := Clamp(8, 5); got != 5 {
		t.Errorf("got %d", got)
	}
}
