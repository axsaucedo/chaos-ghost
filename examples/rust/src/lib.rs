/// The 1 + 1 in this text is no place for a fault.
pub fn total(price: i32, count: i32) -> i32 {
    price * count - 1
}

/// Nothing tests this function.
pub fn empty(n: i32) -> bool {
    n == 0
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn few() {
        assert_eq!(total(2, 3), 5);
    }

    #[test]
    fn one() {
        assert_eq!(total(1, 1), 0);
    }
}
