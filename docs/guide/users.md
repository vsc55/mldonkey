# Users and groups

One core can be used by several people, each one with their own downloads.

- **Administrators** can do everything, and see all the downloads. They are `admin`, and the members of any group of administrators. The group `mldonkey` always exists and is one.
- **The others** see their own downloads and the ones of their groups, and can only change their own. They can't change options, share directories or see the uploads.

```mermaid
flowchart TD
    Q[A user looks at a download] --> A{{"Administrator?"}}
    A -->|yes| ALL[Sees it and can change it]
    A -->|no| O{{"Is it theirs?"}}
    O -->|yes| ALL
    O -->|no| G{{"Are they in the group of the download?"}}
    G -->|yes| SEE[Only sees it]
    G -->|no| NO[Doesn't know that it exists]
```

## Add a user

```
groupadd family false
useradd ana <password> family
```

`false` is for a group without administrators. Without a group, `useradd` makes a normal user. To make another administrator: `useradd <user> <password> mldonkey`.

From the command line, with the core stopped, `mlnet -useradd "<user> <password>"` makes an **administrator**, or changes the password if the user exists.

## What each user has

| | Command | |
| --- | --- | --- |
| Groups | `usergroupadd`, `usergroupdel` `<user> <group>` | |
| Default group | `userdgroup <user> <group>` | its new downloads are of this group. With `None` they are private |
| Directory | `usercommit <user> <dir>` | its finished downloads go to that directory, inside the incoming one |
| Downloads at a time | `userdls <user> <num>` | 0 is without a limit. The others wait |
| Mail | `usermail <user> <mail>` | for a message when a download ends. Each user can change their own |

Without arguments, `users` shows all of them, for administrators. Each user can see who they are with `whoami`, `groups` and `dgroup`.

## Passwords

`passwd <password>` changes your own one, and an administrator can change the one of others with `useradd <user> <new password>`. The other open sessions of that user end.

They are saved in `users.ini` as PBKDF2-SHA256 with a salt: they can't be read from there. The ones of older versions change to this format the first time that the user enters.

## Downloads

| Command | |
| --- | --- |
| `chown <user> <num>` | changes the owner |
| `chgrp <group> <num>` | changes the group, `none` is a private download |

Who adds a download is its owner. To see the owner and the group in the lists of the web interface: `set html_mods_vd_user true` and `set html_mods_vd_group true`.

## Remove them

`userdel <user>` only works if the user has no downloads: give them to another one before. `groupdel <group>` needs a group without members. `admin` and `mldonkey` can't be removed.
