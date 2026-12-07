output "url" {
  value = "http://${aws_instance.flightask.public_dns}/"
}

output "ec2_public_dns_name" {
  value = aws_instance.flightask.public_dns
}
