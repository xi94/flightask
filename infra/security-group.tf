# The website must be public, but SSH only from your own IP.
resource "aws_security_group" "flightask" {
  name        = local.name
  description = "FlightAsk: HTTP from anywhere, SSH from the owner only"
  vpc_id      = data.aws_vpc.default.id
}

resource "aws_vpc_security_group_ingress_rule" "http" {
  security_group_id = aws_security_group.flightask.id
  description       = "Website"
  ip_protocol       = "tcp"
  from_port         = 80
  to_port           = 80
  cidr_ipv4         = "0.0.0.0/0"
}

resource "aws_vpc_security_group_ingress_rule" "ssh" {
  security_group_id = aws_security_group.flightask.id
  description       = "SSH from the owner"
  ip_protocol       = "tcp"
  from_port         = 22
  to_port           = 22
  cidr_ipv4         = var.ssh_cidr
}

# The server must reach GitHub, PyPI, Swedavia and the AI service.
resource "aws_vpc_security_group_egress_rule" "all" {
  security_group_id = aws_security_group.flightask.id
  ip_protocol       = "-1"
  cidr_ipv4         = "0.0.0.0/0"
}
